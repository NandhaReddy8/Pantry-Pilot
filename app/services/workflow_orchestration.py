import asyncio
import logging
from typing import TypedDict, List, Dict, Any, Optional
from langgraph.graph import StateGraph, END
from app.services.receipt_service import receipt_service
from app.services.sku_matching_service import sku_matching_service
from app.services.prediction_service import prediction_service
from app.services.cart_service import cart_service
from app.services.address_service import address_service
from app.core.database import SessionLocal

logger = logging.getLogger("pantry_pilot.workflow_orchestration")

class WorkflowState(TypedDict):
    image_bytes: Optional[bytes]
    address_id: Optional[str]
    ocr_text: Optional[str]
    parsed_items: Optional[List[Dict[str, Any]]]
    matched_items: Optional[List[Dict[str, Any]]]
    predictions: Optional[List[Dict[str, Any]]]
    cart_items: Optional[List[Dict[str, Any]]]
    needs_user_clarification: bool
    clarification_reason: Optional[str]
    cart_warning: Optional[str]

# --- Nodes ---

async def ocr_and_parse_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Combined OCR + parsing in a single node.
    Mistral OCR extracts raw text, Groq normalizes into structured JSON.
    Eliminates the duplicate Mistral API call.
    """
    logger.info("Executing OCR + Parse Node...")
    image_bytes = state.get("image_bytes")

    if not image_bytes:
        raise ValueError("Image bytes are required for OCR processing")

    parsed_data = await receipt_service.parse_receipt_data(image_bytes=image_bytes)

    if not parsed_data or not parsed_data.items:
        raise ValueError("No items extracted from receipt")

    items = []
    for item in parsed_data.items:
        items.append({
            "name": item.name,
            "quantity": item.quantity,
            "price": item.price,
            "unit": item.unit,
            "confidence": getattr(item, "confidence", 1.0),
            "category": item.category or prediction_service.classify_item(item.name)
        })

    logger.info(f"OCR + Parse complete. Extracted {len(items)} items.")
    return {"ocr_text": "extracted", "parsed_items": items}

async def sku_matching_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Maps parsed items to Swiggy Instamart SKUs.
    Resolves address once, runs all matches concurrently with higher parallelism.
    """
    logger.info("Executing SKU Matching Node...")
    parsed_items = state.get("parsed_items") or []

    if not parsed_items:
        return {
            "matched_items": [],
            "needs_user_clarification": False,
            "clarification_reason": None
        }

    address_id = state.get("address_id")
    if not address_id:
        address_id = await address_service.get_default_address_id()

    semaphore = asyncio.Semaphore(10)

    async def match_with_semaphore(item):
        async with semaphore:
            try:
                return await sku_matching_service.match_item_to_sku(
                    item["name"], item["quantity"], address_id=address_id
                )
            except Exception as e:
                logger.error(f"SKU matching failed for '{item['name']}': {e}")
                return {
                    "matched": False,
                    "confidence": 0.0,
                    "action": "CLARIFICATION_MANDATORY",
                    "reason": str(e),
                    "selected_sku": None,
                    "alternatives": []
                }

    tasks = [match_with_semaphore(item) for item in parsed_items]
    match_results = await asyncio.gather(*tasks)

    matched_items = []
    needs_clarify = False
    clarify_reasons = []

    for item, match_res in zip(parsed_items, match_results):
        selected_sku = match_res.get("selected_sku") or {}
        matched_category = item.get("category") or prediction_service.classify_item(
            selected_sku.get("name") or item["name"]
        )
        match_res["category"] = matched_category
        matched_items.append({
            "raw_name": item["name"],
            "quantity": item["quantity"],
            "price": item["price"],
            "category": matched_category,
            "sku_info": match_res
        })

        if match_res["action"] in ["CLARIFICATION_MANDATORY", "ASK_CONFIRMATION"]:
            needs_clarify = True
            clarify_reasons.append(f"Low confidence for '{item['name']}'")

    logger.info(f"SKU matching complete. Matched {len(matched_items)} items.")
    return {
        "matched_items": matched_items,
        "needs_user_clarification": needs_clarify,
        "clarification_reason": "; ".join(clarify_reasons) if needs_clarify else None
    }

async def cart_curator_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Curates the Swiggy Instamart cart using high confidence items.
    """
    logger.info("Executing Cart Curator Node...")
    matched_items = state.get("matched_items") or []

    cart_items_to_add = []
    for item in matched_items:
        sku_info = item.get("sku_info", {})
        action = sku_info.get("action")
        selected_sku = sku_info.get("selected_sku")
        alternatives = sku_info.get("alternatives", [])

        if action == "PROCEED" and selected_sku:
            sku = selected_sku
        elif alternatives:
            logger.info(f"Low confidence for '{item['raw_name']}'. Using alternative: {alternatives[0]['name']}")
            sku = alternatives[0]
        else:
            continue

        raw_qty = item.get("quantity")
        try:
            qty_int = max(1, int(round(float(raw_qty) if raw_qty is not None else 1.0)))
        except Exception:
            qty_int = 1

        cart_items_to_add.append({
            "item_id": sku["product_id"],
            "name": sku["name"],
            "quantity": qty_int,
            "price": sku.get("price"),
            "category": item.get("category") or prediction_service.classify_item(sku["name"]),
            "is_exact_match": action == "PROCEED"
        })

    cart_items_added = []
    cart_warning = None

    if cart_items_to_add:
        logger.info(f"Adding {len(cart_items_to_add)} items to Instamart cart...")
        address_id = state.get("address_id")
        res = await cart_service.update_cart(cart_items_to_add, address_id=address_id)

        if isinstance(res, dict) and not res.get("is_error"):
            successful_spins = {item["spinId"] for item in res.get("successful_items", [])}
            cart_items_added = [
                item for item in cart_items_to_add
                if item["item_id"] in successful_spins
            ]

            # Build user-friendly warnings for quantity adjustments and out-of-stock
            warnings = []
            for adj in res.get("quantity_adjustments", []):
                warnings.append(adj["message"])

            if len(cart_items_added) < len(cart_items_to_add):
                out_of_stock = len(cart_items_to_add) - len(cart_items_added)
                warnings.append(f"{out_of_stock} item(s) could not be added due to stock issues.")

            cart_warning = " | ".join(warnings) if warnings else None
        else:
            if isinstance(res, dict) and res.get("is_error"):
                content_text = ""
                for c in res.get("content", []):
                    if c.get("type") == "text":
                        content_text += c.get("text", "")
                cart_warning = content_text.strip()
            else:
                cart_warning = "Could not connect to Instamart server."

    return {"cart_items": cart_items_added, "cart_warning": cart_warning}

async def pantry_memory_node(state: WorkflowState) -> Dict[str, Any]:
    """
    Batch-inserts purchase history and updates predicted consumption cycles.
    """
    logger.info("Executing Pantry Memory Node...")
    matched_items = state.get("matched_items") or []

    db = SessionLocal()
    try:
        predictions = await prediction_service.update_pantry_memory_and_predict(db, matched_items)
        return {"predictions": predictions}
    finally:
        db.close()

# --- Routing Logic ---

def should_proceed_to_pantry(state: WorkflowState) -> str:
    if state.get("needs_user_clarification", False):
        logger.warning(f"Clarification needed: {state.get('clarification_reason')}")
        return "end_early"
    return "pantry"

# --- Building the Graph ---

workflow = StateGraph(WorkflowState)

workflow.add_node("ocr_and_parse", ocr_and_parse_node)
workflow.add_node("sku_matching", sku_matching_node)
workflow.add_node("cart_curator", cart_curator_node)
workflow.add_node("pantry_memory", pantry_memory_node)

workflow.set_entry_point("ocr_and_parse")
workflow.add_edge("ocr_and_parse", "sku_matching")
workflow.add_edge("sku_matching", "cart_curator")

workflow.add_conditional_edges(
    "cart_curator",
    should_proceed_to_pantry,
    {
        "end_early": END,
        "pantry": "pantry_memory"
    }
)

workflow.add_edge("pantry_memory", END)

workflow_engine = workflow.compile()
