
import os
import asyncio
from google import genai

async def main():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        print("ERROR: GEMINI_API_KEY is missing!")
        return

    client = genai.Client(api_key=api_key)

    try:
        print("🦋 Connecting to Gemini...")

        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=os.getenv(
                    "GEMINI_MODEL",
                    "gemini-3.8-flash"
                ),
                contents="Say hello in five words."
            ),
            timeout=90
        )

        print("SUCCESS!")
        print("Eris:", response.text)

    except Exception as error:
        print("FAILED!")
        print(type(error).__name__)
        print(str(error))

    finally:
        await client.aio.aclose()

asyncio.run(main())
