
import os
import discord
from google import genai

# ==================================
# ERIS - DISCORD AI BOT
# ==================================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

MODEL = "gemini-3.5-flash-lite"

print("Starting Eris...")

# Check API keys
if not DISCORD_TOKEN:
    raise ValueError("DISCORD_TOKEN is missing!")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing!")

# ==================================
# DISCORD CONFIGURATION
# ==================================

intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)

# ==================================
# GEMINI CONFIGURATION
# ==================================

gemini = genai.Client(api_key=GEMINI_API_KEY)

# ==================================
# ERIS PERSONALITY
# ==================================

SYSTEM_PROMPT = """
You are Eris, a friendly AI assistant.

Your personality:
- Friendly, sweet and intelligent.
- Helpful and conversational.
- A little magical and playful.
- Respond naturally like a real conversation.
- Use emojis occasionally.
- Keep answers clear and useful.
"""

# ==================================
# BOT ONLINE EVENT
# ==================================

@client.event
async def on_ready():
    print("--------------------------------")
    print("ERIS IS ONLINE!")
    print(f"Logged in as: {client.user}")
    print("Waiting for messages...")
    print("--------------------------------")


# ==================================
# MESSAGE HANDLER
# ==================================

@client.event
async def on_message(message):

    # Ignore messages from bots
    if message.author.bot:
        return

    # Ignore empty messages
    if not message.content.strip():
        return

    print(
        f"MESSAGE RECEIVED: "
        f"{message.author}: {message.content}"
    )

    async with message.channel.typing():

        try:
            print("Connecting to Gemini...")

            response = await gemini.aio.models.generate_content(
                model=MODEL,
                contents=(
                    SYSTEM_PROMPT
                    + "\n\nUser message: "
                    + message.content
                )
            )

            reply = response.text

            if not reply:
                reply = "My magic is a little quiet right now! 💙"

            # Send replies in chunks
            for i in range(0, len(reply), 1900):
                await message.reply(
                    reply[i:i + 1900]
                )

            print("ERIS REPLIED SUCCESSFULLY!")

        except Exception as error:

            print(f"AI ERROR: {repr(error)}")

            try:
                await message.reply(
                    "Oops! Something went wrong with my magic. "
                    "Please try again! 💙"
                )

            except Exception as discord_error:
                print(
                    f"DISCORD ERROR: {repr(discord_error)}"
                )


# ==================================
# START ERIS
# ==================================

client.run(DISCORD_TOKEN)

