import base64
import json
import logging
import httpx
from typing import Dict, Any
from app.core.config import settings

logger = logging.getLogger("pantry_pilot.mistral_client")


class MistralOCRClient:
    """
    Mistral OCR API client using the dedicated /v1/ocr endpoint.
    Extracts raw text from receipt images, then uses Groq LLM
    to correct OCR errors and produce clean structured JSON.
    """

    def __init__(self):
        self.api_key = settings.MISTRAL_OCR_API_KEY
        self.ocr_url = "https://api.mistral.ai/v1/ocr"
        self.model = "mistral-ocr-latest"
        self.client = httpx.AsyncClient(
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
        )

    async def extract_text_from_image(self, image_bytes: bytes) -> str:
        """
        Extracts raw OCR markdown text from receipt image via Mistral OCR API.
        """
        base64_image = base64.b64encode(image_bytes).decode("utf-8")

        payload = {
            "model": self.model,
            "document": {
                "type": "image_url",
                "image_url": f"data:image/jpeg;base64,{base64_image}"
            }
        }

        response = await self.client.post(
            self.ocr_url,
            json=payload,
            timeout=60.0
        )

        if response.status_code != 200:
            error_detail = response.text
            logger.error(f"Mistral OCR API error {response.status_code}: {error_detail}")
            raise RuntimeError(f"Mistral OCR failed with status {response.status_code}: {error_detail}")

        result = response.json()
        pages = result.get("pages", [])
        extracted_text = "\n".join(page.get("markdown", "") for page in pages)

        logger.info(f"Mistral OCR extraction successful. Text length: {len(extracted_text)}")
        return extracted_text

    async def parse_receipt_to_json(self, image_bytes: bytes) -> Dict[str, Any]:
        """
        Two-stage pipeline:
        1. Mistral OCR — fast, accurate structure/price extraction, but garbled product names
        2. Groq LLM — corrects OCR name errors and outputs clean structured JSON
        """
        from app.core.groq_client import groq_client

        ocr_text = await self.extract_text_from_image(image_bytes)

        if not ocr_text or not ocr_text.strip():
            raise RuntimeError("Mistral OCR returned empty text — no content detected in image")

        prompt = f"""You are a receipt parser. Below is raw OCR text extracted from an Indian grocery receipt.
The OCR has captured all items but product names may contain character recognition errors
(e.g., "F0rtune" instead of "Fortune", "Ash1rvaad" instead of "Ashirvaad").

RULES:
1. Fix OCR errors in product names using your knowledge of Indian grocery brands and products.
2. Extract EVERY item — do NOT skip any.
3. PRICE RULE: Indian receipts often have columns: Qty, Rate (per unit), Value/Amount (total).
   - ALWAYS use the VALUE/AMOUNT column (total billed amount), NOT the Rate column.
   - If you see Qty=0.332, Rate=67.50, Value=22.41 → use price=22.41 (not 67.50).
   - If only one price column exists, use that.
4. QUANTITY RULE: Cross-verify quantities. If Qty × Rate ≈ Value, trust that math.
   If the OCR'd quantity doesn't match (e.g., Qty=0.482 but 0.452 × 161 ≈ 72.77), use the mathematically correct quantity.
5. Identify the correct unit (kg, g, ml, L, pack, pcs) from context.
6. CATEGORY RULE: Classify each item into exactly one category based on its nature:
   - "perishable": items that spoil quickly (milk, curd, bread, eggs, fruits, vegetables, paneer, meat, fish, yogurt, juice, cheese, butter, cream, fresh herbs)
   - "non_perishable": long-shelf-life food items (rice, atta, flour, oil, sugar, salt, dal, lentils, spices, masala, biscuits, noodles, pasta, ghee, pickles, jams, sauces, chips, dry fruits, tea, coffee, honey, cereals, oats, health drinks)
   - "household": home maintenance items (detergent, soap bars for clothes, dishwash, cleaner, tissue, paper, bulbs, batteries, matchbox, agarbatti, dhoop, candles, foil, cling wrap, garbage bags, insect repellent, room freshener)
   - "personal_care": body/hygiene items (soap, shampoo, toothpaste, toothbrush, face wash, lotion, cream, deodorant, razor, sanitary pads, diapers, hair oil, sunscreen, hand sanitizer)

OCR Text:
---
{ocr_text}
---

Return ONLY valid JSON:
{{
    "merchant_name": "Store Name or null",
    "date": "YYYY-MM-DD or null",
    "total_amount": 0.0,
    "items": [
        {{
            "name": "Corrected product name with size/variant (e.g. Amul Gold Milk 500ml)",
            "quantity": 1.0,
            "unit": "kg/g/ml/L/pack/pcs",
            "price": 0.0,
            "confidence": 0.95,
            "category": "perishable/non_perishable/household/personal_care",
            "alternative_names": []
        }}
    ]
}}"""

        response_text = await groq_client.chat_completion(
            messages=[
                {"role": "system", "content": "You are an expert Indian grocery receipt parser. Fix OCR errors in product names. Output valid JSON only. Never skip items."},
                {"role": "user", "content": prompt}
            ],
            model=settings.ADVANCED_MODEL,
            json_mode=True,
            temperature=0.1
        )

        parsed_data = json.loads(response_text)
        items_count = len(parsed_data.get("items", []))
        logger.info(f"Groq receipt parsing successful. Found {items_count} items with corrected names")
        return parsed_data

    async def close(self):
        await self.client.aclose()


mistral_ocr_client = MistralOCRClient()
