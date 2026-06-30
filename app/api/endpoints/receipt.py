from fastapi import APIRouter, UploadFile, File, HTTPException
import logging
from app.services.receipt_service import receipt_service, ReceiptData

router = APIRouter()
logger = logging.getLogger("pantry_pilot.api.receipt")

@router.post("/upload", response_model=ReceiptData)
async def upload_receipt(file: UploadFile = File(...)):
    """
    Uploads a grocery bill receipt image.
    Uses Mistral OCR to extract and parse structured grocery data.
    """
    # Validate file extension
    filename = file.filename.lower()
    if not (filename.endswith(".jpg") or filename.endswith(".jpeg") or filename.endswith(".png")):
        raise HTTPException(
            status_code=400,
            detail="Invalid file format. Only JPG, JPEG, and PNG are supported."
        )

    try:
        # Read raw image bytes
        image_bytes = await file.read()
        
        if not image_bytes:
            raise HTTPException(
                status_code=422,
                detail="Received empty file."
            )

        # Parse receipt directly using Mistral OCR
        structured_data = await receipt_service.parse_receipt_data(image_bytes=image_bytes)
        
        if not structured_data.items:
            raise HTTPException(
                status_code=422,
                detail="Could not extract any items from the receipt image."
            )
        
        return structured_data
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during receipt processing: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Receipt processing failed: {str(e)}"
        )
