import base64
import json
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from app.core.mistral_client import mistral_ocr_client

logger = logging.getLogger("pantry_pilot.receipt_service")

# --- Pydantic Models for Validation ---
class ReceiptItem(BaseModel):
    name: str = Field(description="Name of the grocery product normalized (e.g. 'Amul Gold Milk 500ml')")
    quantity: float = Field(default=1.0, description="Quantity of the item purchased")
    price: float = Field(description="Total price or unit price of this item")
    unit: Optional[str] = Field(default=None, description="Unit of measurement (e.g. 'pack', 'litres', 'kg', 'ml')")
    confidence: float = Field(default=1.0, description="OCR confidence score (0.0-1.0)")
    category: Optional[str] = Field(default=None, description="Item category: perishable, non_perishable, household, personal_care")
    alternative_names: Optional[List[str]] = Field(default=None, description="Alternative product names if unclear")

class ReceiptData(BaseModel):
    merchant_name: Optional[str] = Field(default=None, description="Name of the merchant/supermarket")
    date: Optional[str] = Field(default=None, description="Date of purchase (YYYY-MM-DD or standard formats)")
    items: List[ReceiptItem] = Field(default_factory=list, description="List of grocery items found in the receipt")
    total_amount: Optional[float] = Field(default=None, description="Total order amount listed on receipt")

class ReceiptService:
    """
    Receipt parsing service using Mistral OCR API.
    Handles OCR extraction and structured data parsing.
    """
    
    async def extract_text_from_image(self, image_bytes: bytes) -> str:
        """
        Extracts raw text from receipt image using Mistral OCR.
        """
        return await mistral_ocr_client.extract_text_from_image(image_bytes)

    async def parse_receipt_data(self, ocr_text: Optional[str] = None, image_bytes: Optional[bytes] = None) -> ReceiptData:
        """
        Parses receipt to structured data.
        Uses Mistral OCR directly on image for best accuracy.
        
        Args:
            ocr_text: Optional raw OCR text (ignored - for backwards compatibility)
            image_bytes: Receipt image bytes for direct OCR parsing
        
        Returns:
            ReceiptData with parsed items
        """
        try:
            # Directly use Mistral OCR client - it handles all the parsing
            if image_bytes:
                parsed_json = await mistral_ocr_client.parse_receipt_to_json(image_bytes)
            else:
                raise ValueError("Receipt image bytes are required")
            
            return ReceiptData(**parsed_json)
            
        except Exception as e:
            logger.error(f"Receipt parsing failed: {e}")
            raise

receipt_service = ReceiptService()
