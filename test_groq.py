import asyncio
import httpx
import base64
import json
import re

import os
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

async def test():
    import os
    # Find first jpg in uploads
    upload_dir = "uploads"
    files = [f for f in os.listdir(upload_dir) if f.endswith('.jpg')]
    if not files:
        print("No files found")
        return
    
    filepath = os.path.join(upload_dir, files[0])
    print(f"Testing with: {filepath}")
    
    with open(filepath, 'rb') as f:
        b64 = base64.b64encode(f.read()).decode('utf-8')
    
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": "Analyse this image. Return JSON only with keys: description, objects, mood, colors, scene_type. No markdown, pure JSON only."}
            ]
        }],
        "max_tokens": 500
    }
    
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload)
        data = r.json()
        raw = data['choices'][0]['message']['content']
        print("RAW RESPONSE:")
        print(repr(raw))
        print("\nFirst 200 chars:")
        print(raw[:200])

asyncio.run(test())
