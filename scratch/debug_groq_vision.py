import asyncio
import httpx
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.core.config import settings

async def debug_groq_vision():
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    dummy_base64 = (
        "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP////////////////////////////////////"
        "//////////////////////////////////////////////////wgALCAABAAEBAREA/8QA"
        "FhADAAAAAAAAAAAAAAAAAAAAAP/gALQBAAAAAAAAAAAAAAAAAAAAAP/aAAwDAQACEQMRAD"
        "8AUP/Z"
    )
    
    payload = {
        "model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Describe this image in one word."},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{dummy_base64}"
                        }
                    }
                ]
            }
        ],
        "temperature": 0.1
    }
    
    async with httpx.AsyncClient() as client:
        res = await client.post(url, json=payload, headers=headers)
        print("Status Code:", res.status_code)
        print("Response Text:", res.text)

if __name__ == "__main__":
    asyncio.run(debug_groq_vision())
