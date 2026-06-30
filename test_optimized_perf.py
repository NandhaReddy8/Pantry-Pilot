import asyncio
import os
import sys
import time

sys.path.append(os.path.abspath(os.path.dirname(__file__)))

from app.services.workflow_orchestration import workflow_engine

async def main():
    image_path = r"C:\Users\sivak\.gemini\antigravity-ide\brain\3ef51ee4-2c33-4f8a-b4b8-c700f956a0d7\media__1781241736612.png"
    if not os.path.exists(image_path):
        print(f"Image not found at {image_path}")
        return

    with open(image_path, "rb") as f:
        image_bytes = f.read()

    initial_state = {
        "image_bytes": image_bytes,
        "ocr_text": None,
        "parsed_items": None,
        "matched_items": None,
        "predictions": None,
        "cart_items": None,
        "needs_user_clarification": False,
        "clarification_reason": None
    }

    start = time.time()
    print("Invoking optimized LangGraph receipt workflow...")
    try:
        final_state = await workflow_engine.ainvoke(initial_state)
        elapsed = time.time() - start
        print("\n=== Workflow Completed Successfully ===")
        print(f"Execution time: {elapsed:.2f} seconds!")
        print("Parsed items count:", len(final_state.get("parsed_items") or []))
        print("Matched items count:", len(final_state.get("matched_items") or []))
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
