from fastapi import APIRouter, UploadFile, File, HTTPException, Query
import logging
from typing import Optional
from app.services.workflow_orchestration import workflow_engine

router = APIRouter()
logger = logging.getLogger("pantry_pilot.api.orchestration")

@router.post("/process-receipt")
async def process_receipt(file: Optional[UploadFile] = File(None), address_id: Optional[str] = Query(None)):
    """
    Triggers the end-to-end LangGraph workflow for Pantry Pilot:
    1. Preprocesses image and runs OCR.
    2. Uses LLM to parse text into structured JSON.
    3. Performs semantic matching to find corresponding Swiggy Instamart SKUs.
    4. Evaluates confidence scores. If low confidence is flagged, stops early for user confirmation.
    5. Saves items to Pantry History & schedules in PostgreSQL.
    6. Automatically populates the Instamart cart with approved matches.
    """
    image_bytes = None
    if file:
        filename = file.filename.lower()
        if not (filename.endswith(".jpg") or filename.endswith(".jpeg") or filename.endswith(".png")):
            raise HTTPException(
                status_code=400,
                detail="Invalid file format. Only JPG, JPEG, and PNG are supported."
            )
        image_bytes = await file.read()

    # Initial state for LangGraph
    initial_state = {
        "image_bytes": image_bytes,
        "address_id": address_id,
        "ocr_text": None,
        "parsed_items": None,
        "matched_items": None,
        "predictions": None,
        "cart_items": None,
        "needs_user_clarification": False,
        "clarification_reason": None,
        "cart_warning": None
    }

    import time
    start_time = time.time()
    try:
        logger.info("Starting LangGraph receipt workflow...")
        final_state = await workflow_engine.ainvoke(initial_state)
        elapsed = time.time() - start_time
        
        # Format a clean HTTP response
        return {
            "success": True,
            "ocr_text_extracted": final_state.get("ocr_text") is not None,
            "needs_user_clarification": final_state.get("needs_user_clarification", False),
            "clarification_reason": final_state.get("clarification_reason"),
            "parsed_items": final_state.get("parsed_items") or [],
            "matched_items": final_state.get("matched_items") or [],
            "predictions": final_state.get("predictions") or [],
            "cart_items_added": final_state.get("cart_items") or [],
            "cart_warning": final_state.get("cart_warning"),
            "execution_time_seconds": round(elapsed, 2)
        }
    except Exception as e:
        logger.error(f"LangGraph execution error: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Workflow execution failed: {str(e)}"
        )
