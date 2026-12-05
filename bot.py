
import os
import discord
from google import genai

# API KEYS
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

print("Starting Eris...")

# Check API keys
if not DISCORD_TOKEN:
    raise ValueError("DISCORD_TOKEN is missing!")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing!")

# Discord setup
intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)

# Gemini setup
gemini = genai.Client(api_key=GEMINI_API_KEY)

MODEL = "gemini-3.5-flash-lite"


@client.event
async def on_ready():
    print(f"Eris is online! Logged in as {client.user}")


@client.event
async def on_message(message):

    # Ignore bots
    if message.author.bot:
        return

    # Ignore empty messages
    if not message.content.strip():
        return

    # Reply only when mentioned or in a DM
    if client.user not in message.mentions and not isinstance(
        message.channel, discord.DMChannel
    ):
        return

    print(f"MESSAGE RECEIVED: {message.content}")

    async with message.channel.typing():

        try:
            print("Connecting to Gemini...")

            response = await gemini.aio.models.generate_content(
                model=MODEL,
                contents=message.content
            )

            reply = response.text

            if not reply:
                reply = "I'm sorry! I couldn't think of a reply."

            # Discord message limit is 2000 characters
            for i in range(0, len(reply), 1900):
                await message.reply(reply[i:i + 1900])

            print("ERIS REPLIED SUCCESSFULLY!")

        except Exception as error:
            print(f"AI ERROR: {error}")

            await message.reply(
                "I'm having a little trouble thinking right now. Please try again! 💙"
            )


# Start bot
client.run(DISCORD_TOKEN)
