import asyncio
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.core.groq_client import groq_client

async def test_scout_vision():
    # Create a tiny 1x1 dummy black JPEG base64 string
    dummy_base64 = (
        "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP////////////////////////////////////"
        "//////////////////////////////////////////////////wgALCAABAAEBAREA/8QA"
        "FhADAAAAAAAAAAAAAAAAAAAAAP/gALQBAAAAAAAAAAAAAAAAAAAAAP/aAAwDAQACEQMRAD"
        "8AUP/Z"
    )
    print("Testing llama-4-scout vision completion...")
    try:
        res = await groq_client.vision_completion(
            prompt="Describe this image in one word.",
            base64_image=dummy_base64,
            model="meta-llama/llama-4-scout-17b-16e-instruct"
        )
        print("Success! Response:", res)
    except Exception as e:
        print("Failed:", e)

if __name__ == "__main__":
    asyncio.run(test_scout_vision())
