
import os
import discord
from google import genai

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

print("Starting Eris...")

intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)

gemini = genai.Client(api_key=GEMINI_API_KEY)

@client.event
async def on_ready():
    print(f"ERIS ONLINE: {client.user}")

@client.event
async def on_message(message):
    print(f"MESSAGE RECEIVED: {message.content}")

    if message.author.bot:
        return

    if not message.content.strip():
        return

    try:
        print("Connecting to Gemini...")

        async with message.channel.typing():
            response = await gemini.aio.models.generate_content(
               model="gemini-3.5-flash-lite",
                contents=(
                    "You are Eris, a friendly, sweet and helpful AI companion. "
                    "Reply naturally and warmly.\n\n"
                    + message.content
                )
            )

            reply = response.text

            if reply:
                await message.reply(reply[:1900])
                print("REPLY SENT!")
            else:
                print("Gemini returned an empty response.")

    except Exception as e:
        print(f"AI ERROR: {type(e).__name__}: {e}")

client.run(DISCORD_TOKEN)

