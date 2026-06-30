from typing import Dict, Any, List, Optional
from app.services.swiggy_mcp import swiggy_mcp_client
from app.services.address_service import address_service

import logging

logger = logging.getLogger("pantry_pilot.cart_service")

UNRECOVERABLE_ERRORS = [
    "store is currently unavailable",
    "store is closed",
    "address is not serviceable",
    "not serviceable at the moment",
]

PARTIAL_AVAILABILITY_ERRORS = [
    "limit breached",
    "quantity limit",
    "partially available",
]


def _is_unrecoverable(error_text: str) -> bool:
    error_lower = error_text.lower()
    return any(phrase in error_lower for phrase in UNRECOVERABLE_ERRORS)


def _is_partial_availability(error_text: str) -> bool:
    error_lower = error_text.lower()
    return any(phrase in error_lower for phrase in PARTIAL_AVAILABILITY_ERRORS)


def _extract_error_text(res: Dict[str, Any]) -> str:
    content_text = ""
    for c in res.get("content", []):
        if c.get("type") == "text":
            content_text += c.get("text", "")
    return content_text.strip()


class CartService:
    async def get_cart(self) -> Dict[str, Any]:
        return await swiggy_mcp_client.call_tool("get_cart", {})

    async def update_cart(self, items: List[Dict[str, Any]], address_id: Optional[str] = None) -> Dict[str, Any]:
        if not address_id:
            address_id = await address_service.get_default_address_id()
            if not address_id:
                return {
                    "is_error": True,
                    "content": [{"type": "text", "text": "Failed to resolve a default delivery address."}]
                }

        mapped_items = []
        for item in items:
            spin_id = item.get("spinId") or item.get("item_id")
            mapped_items.append({
                "spinId": spin_id,
                "quantity": item.get("quantity"),
                "name": item.get("name", spin_id)
            })

        # Try batch update
        res = await swiggy_mcp_client.call_tool("update_cart", {
            "selectedAddressId": address_id,
            "items": [{"spinId": i["spinId"], "quantity": i["quantity"]} for i in mapped_items]
        })

        if not res.get("is_error"):
            res["successful_items"] = mapped_items
            res["quantity_adjustments"] = []
            return res

        error_text = _extract_error_text(res)
        logger.warning(f"Batch cart update failed: {error_text}")

        if _is_unrecoverable(error_text):
            logger.error("Store/address unavailable — skipping all retries.")
            return res

        # Batch failed — fall back to progressive one-by-one to find max available qty per item
        logger.info("Falling back to progressive cart updates with quantity negotiation...")
        await self.clear_cart()

        successful_items = []
        quantity_adjustments = []
        last_success_res = {"is_error": False, "content": [{"type": "text", "text": "Cart updated progressively."}]}

        for item in mapped_items:
            original_qty = item["quantity"]
            added_qty = await self._find_max_quantity(
                item, successful_items, address_id, original_qty
            )

            if added_qty > 0:
                added_item = {"spinId": item["spinId"], "quantity": added_qty}
                successful_items.append(added_item)

                if added_qty < original_qty:
                    adjustment = {
                        "name": item["name"],
                        "spinId": item["spinId"],
                        "requested_qty": original_qty,
                        "added_qty": added_qty,
                        "message": f"Only {added_qty} of {original_qty} available for '{item['name']}'"
                    }
                    quantity_adjustments.append(adjustment)
                    logger.info(f"Quantity adjusted: '{item['name']}' — requested {original_qty}, added {added_qty}")
            else:
                logger.warning(f"Item '{item['name']}' ({item['spinId']}) is out of stock — skipped.")
                quantity_adjustments.append({
                    "name": item["name"],
                    "spinId": item["spinId"],
                    "requested_qty": original_qty,
                    "added_qty": 0,
                    "message": f"'{item['name']}' is out of stock and could not be added"
                })

        if not successful_items:
            return res

        logger.info(f"Progressive update: {len(successful_items)}/{len(mapped_items)} items added.")
        last_success_res["successful_items"] = successful_items
        last_success_res["quantity_adjustments"] = quantity_adjustments
        return last_success_res

    async def _find_max_quantity(
        self,
        item: Dict[str, Any],
        existing_items: List[Dict[str, Any]],
        address_id: str,
        requested_qty: int
    ) -> int:
        """
        Binary-search style: tries requested qty, then halves down to find
        the maximum quantity Swiggy will accept for this item.
        """
        # First try the full requested quantity
        candidate = existing_items + [{"spinId": item["spinId"], "quantity": requested_qty}]
        res = await swiggy_mcp_client.call_tool("update_cart", {
            "selectedAddressId": address_id,
            "items": candidate
        })

        if not res.get("is_error"):
            return requested_qty

        error_text = _extract_error_text(res)
        if _is_unrecoverable(error_text):
            return 0

        # If qty > 1, binary search for the max available quantity
        if requested_qty <= 1:
            return 0

        low, high, best = 1, requested_qty - 1, 0

        while low <= high:
            mid = (low + high) // 2
            candidate = existing_items + [{"spinId": item["spinId"], "quantity": mid}]
            res = await swiggy_mcp_client.call_tool("update_cart", {
                "selectedAddressId": address_id,
                "items": candidate
            })

            if not res.get("is_error"):
                best = mid
                low = mid + 1
            else:
                err = _extract_error_text(res)
                if _is_unrecoverable(err):
                    return 0
                high = mid - 1

        return best

    async def clear_cart(self) -> Dict[str, Any]:
        return await swiggy_mcp_client.call_tool("clear_cart", {})


cart_service = CartService()
