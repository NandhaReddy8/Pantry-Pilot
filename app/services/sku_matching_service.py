import logging
import json
from typing import List, Dict, Any, Tuple, Optional
from app.services.product_service import product_service
# from app.services.qdrant_client_service import qdrant_service  # Disabled: Ollama/Qdrant not in use
# from app.core.ollama_client import ollama_client  # Disabled: embeddings not needed currently

logger = logging.getLogger("pantry_pilot.sku_matching")

class SKUMatchingService:
    def __init__(self):
        self.threshold_proceed = 0.60
        self.threshold_confirm = 0.40

    async def match_item_to_sku(self, item_name: str, quantity: float = 1.0, address_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Executes confidence-driven SKU matching.
        Runs Qdrant cache search and Swiggy live search in parallel.
        """
        logger.info(f"Matching receipt item '{item_name}' to Instamart SKU...")

        # Query Swiggy live search (single source of truth)
        try:
            swiggy_res = await product_service.search_products(item_name, limit=5, address_id=address_id)
        except Exception as e:
            logger.error(f"Swiggy Live MCP search failed for '{item_name}': {e}")
            swiggy_res = None

        live_candidates = []
        if not swiggy_res:
            logger.error(f"No response from Swiggy for '{item_name}'")
        elif swiggy_res.get("is_error"):
            logger.error(f"Swiggy search error for '{item_name}'")
        else:
            try:
                raw_result = swiggy_res.get("raw_result", {})
                structured = raw_result.get("structuredContent", {})
                products = structured.get("products", [])
                if products:
                    live_candidates.extend(products)
                else:
                    content_list = swiggy_res.get("content", [])
                    for content in content_list:
                        if content.get("type") == "text":
                            txt = content.get("text", "")
                            if txt.startswith("Data:\n"):
                                txt = txt[6:].strip()
                            try:
                                products_data = json.loads(txt)
                                if isinstance(products_data, list):
                                    live_candidates.extend(products_data)
                                elif isinstance(products_data, dict) and "products" in products_data:
                                    live_candidates.extend(products_data["products"])
                            except Exception:
                                pass
            except Exception as e:
                logger.error(f"Swiggy result parsing failed: {e}")

        # Normalize candidates format
        all_candidates: Dict[str, Dict[str, Any]] = {}
        
        # Process live candidates first (highest fresh truth)
        for item in live_candidates:
            variations = item.get("variations", [])
            variation = variations[0] if variations else {}
            
            pid = variation.get("spinId") or item.get("productId") or item.get("id") or item.get("itemId")
            pname = item.get("displayName") or item.get("name") or item.get("title")
            price = variation.get("price", {}).get("offerPrice") or variation.get("price", {}).get("mrp") or item.get("price") or item.get("outOfStock", False)
            
            if pid and pname:
                all_candidates[pid] = {
                    "product_id": str(pid),
                    "name": pname,
                    "price": price,
                    "source": "swiggy_mcp_live",
                    "payload": item
                }

        # Qdrant cache disabled — uncomment below to re-enable when Ollama is running
        # for qc in qdrant_candidates:
        #     pid = qc["product_id"]
        #     if pid not in all_candidates:
        #         all_candidates[pid] = {
        #             "product_id": pid,
        #             "name": qc["name"],
        #             "price": qc["payload"].get("price"),
        #             "source": "qdrant_cache",
        #             "payload": qc["payload"]
        #         }

        if not all_candidates:
            return {
                "matched": False,
                "confidence": 0.0,
                "action": "CLARIFICATION_MANDATORY",
                "reason": f"No candidates found in Instamart for '{item_name}'",
                "selected_sku": None,
                "alternatives": []
            }

        # 3. Reranking & Confidence evaluation
        ranked_candidates = []
        for pid, cand in all_candidates.items():
            score = self._calculate_similarity(item_name, cand["name"])
            ranked_candidates.append((score, cand))

        ranked_candidates.sort(key=lambda x: x[0], reverse=True)
        best_score, best_cand = ranked_candidates[0]
        
        # Determine confidence status action
        if best_score >= self.threshold_proceed:
            action = "PROCEED"
        elif best_score >= self.threshold_confirm:
            action = "ASK_CONFIRMATION"
        else:
            action = "CLARIFICATION_MANDATORY"

        # Extract alternatives (same product type from different brands)
        alternatives = self._extract_alternatives(
            item_name, 
            ranked_candidates, 
            best_score
        )

        return {
            "matched": True,
            "confidence": round(best_score, 2),
            "action": action,
            "reason": f"Best match candidate scored {best_score:.2f} using hybrid text comparison.",
            "selected_sku": best_cand,
            "alternatives": alternatives
        }

    def _extract_alternatives(
        self, 
        item_name: str, 
        ranked_candidates: List, 
        best_score: float
    ) -> List[Dict[str, Any]]:
        """
        Extracts meaningful alternatives for user selection.
        If best match has low confidence, suggests similar products from different brands.
        """
        alternatives = []
        
        # If best match is high confidence, include next 2-3 options
        if best_score >= self.threshold_proceed:
            alternatives = [c for score, c in ranked_candidates[1:4]]
        else:
            # Low confidence: filter alternatives by product type/category
            product_category = self._extract_product_category(item_name)
            same_category_items = [
                (score, cand) for score, cand in ranked_candidates[1:]
                if self._extract_product_category(cand["name"]) == product_category
            ]
            alternatives = [c for score, c in same_category_items[:3]]
        
        return alternatives

    def _extract_product_category(self, product_name: str) -> str:
        """
        Extracts product category/type from product name.
        E.g., "Tata Salt 1kg" -> "salt", "Amul Milk 500ml" -> "milk"
        """
        name_lower = product_name.lower()
        
        # Common product types
        categories = {
            "salt": ["salt"],
            "milk": ["milk"],
            "oil": ["oil"],
            "atta": ["atta", "flour"],
            "dal": ["dal", "lentil"],
            "rice": ["rice"],
            "sugar": ["sugar"],
            "butter": ["butter"],
            "cheese": ["cheese"],
            "yogurt": ["yogurt", "curd"],
            "spice": ["spice", "masala", "turmeric", "chilli"],
            "soap": ["soap"],
            "detergent": ["detergent", "wash", "excel"],
            "shampoo": ["shampoo"],
            "toothpaste": ["toothpaste"],
            "tea": ["tea"],
            "coffee": ["coffee"],
            "biscuit": ["biscuit", "cookie"],
            "bread": ["bread"],
            "juice": ["juice"],
            "water": ["water"],
        }
        
        for category, keywords in categories.items():
            for keyword in keywords:
                if keyword in name_lower:
                    return category
        
        return "other"

    def _calculate_similarity(self, query: str, candidate_name: str) -> float:
        """
        Calculates lexical match similarity ratio (0.0 to 1.0)
        using simple word-overlap intersection/union ratio.
        """
        q_words = set(query.lower().split())
        c_words = set(candidate_name.lower().split())
        
        if not q_words or not c_words:
            return 0.0
            
        intersection = q_words.intersection(c_words)
        union = q_words.union(c_words)
        
        # Word overlap ratio
        overlap_ratio = len(intersection) / len(q_words)
        
        # Sequence order adjustment (bonus for exact matches or starting matching words)
        bonus = 0.0
        if query.lower() in candidate_name.lower():
            bonus += 0.1
        if candidate_name.lower().startswith(query.lower()[:5]):
            bonus += 0.05
            
        return min(overlap_ratio + bonus, 1.0)

sku_matching_service = SKUMatchingService()
