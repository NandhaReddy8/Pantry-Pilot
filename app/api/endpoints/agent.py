from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import logging
from app.services.agent_service import agent_service
from app.services.sku_matching_service import sku_matching_service
from app.services.cart_service import cart_service

router = APIRouter()
logger = logging.getLogger("pantry_pilot.api.agent")

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str
    history: List[ChatMessage] = []
    address_id: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    items_added: List[Dict[str, Any]]
    cart_warning: Optional[str] = None
    suggested_questions: List[str] = []

@router.post("/agent/chat", response_model=ChatResponse)
async def chat_with_agent(request: ChatRequest):
    """
    POST /api/v1/agent/chat
    Converses with the Grocery Autopilot Agent using ADVANCED_MODEL.
    Automatically matches predicted/requested items to Swiggy Instamart SKUs and populates the cart.
    """
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    try:
        # Get AI completion with history context
        history_list = [{"role": msg.role, "content": msg.content} for msg in request.history]
        result = await agent_service.get_response(request.message, history=history_list)
        text_response = result.get("response", "")
        items_to_add = result.get("items_to_add", [])

        items_added = []
        cart_warning = None

        if items_to_add:
            cart_items = []
            for item in items_to_add:
                name = item.get("name")
                qty = item.get("quantity", 1)
                
                # Perform SKU matching
                match_res = await sku_matching_service.match_item_to_sku(
                    item_name=name,
                    quantity=qty,
                    address_id=request.address_id
                )
                
                if match_res.get("matched") and match_res.get("selected_sku"):
                    sku = match_res["selected_sku"]
                    cart_items.append({
                        "item_id": sku["product_id"],
                        "name": sku["name"],
                        "quantity": max(1, int(qty))
                    })
                    items_added.append({
                        "name": sku["name"],
                        "quantity": max(1, int(qty)),
                        "price": sku.get("price")
                    })
            
            # If matches found, update the cart
            if cart_items:
                cart_res = await cart_service.update_cart(cart_items, address_id=request.address_id)
                if isinstance(cart_res, dict) and cart_res.get("is_error"):
                    content_text = ""
                    for c in cart_res.get("content", []):
                        if c.get("type") == "text":
                            content_text += c.get("text", "")
                    cart_warning = content_text.strip() or "Failed to add items to cart."
                elif isinstance(cart_res, dict) and "successful_items" in cart_res:
                    success_spins = {item["spinId"] for item in cart_res["successful_items"]}
                    # Filter items_added to only what was successfully added
                    items_added = [
                        item for item in items_added
                        if any(item["name"] in cart_item["name"] for cart_item in cart_items if cart_item["item_id"] in success_spins)
                    ]
                    if len(items_added) < len(cart_items):
                        cart_warning = "Some items could not be added (out of stock or limit breached)."
                else:
                    cart_warning = "Could not connect to Instamart server."

        # If items were added, append a helpful notification to the markdown response
        if items_added:
            added_list_str = "\n".join([f"- **{it['name']}** (Qty: {it['quantity']})" for it in items_added])
            added_notice = f"\n\n---\n\n🛒 **[Autopilot Action] Added to your Instamart Cart:**\n{added_list_str}"
            if cart_warning:
                added_notice += f"\n\n⚠️ *Warning: {cart_warning}*"
            text_response += added_notice

        return ChatResponse(
            response=text_response,
            items_added=items_added,
            cart_warning=cart_warning,
            suggested_questions=result.get("suggested_questions", [])
        )

    except Exception as e:
        logger.error(f"Error in chat_with_agent endpoint: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Agent conversational reasoning failed: {str(e)}"
        )
