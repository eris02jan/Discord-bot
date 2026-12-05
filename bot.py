
import os
import discord
from google import genai
from collections import defaultdict

# API keys
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Gemini AI
gemini = genai.Client(api_key=GEMINI_API_KEY)
MODEL = "gemini-2.5-flash"

# Discord setup
intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)

# Short conversation memory for each channel
history = defaultdict(list)

PERSONALITY = """
You are Eris, a friendly and intelligent AI companion.
You are sweet, cheerful, caring, playful and helpful.
You speak naturally like a real friend.
Your answers should be clear and conversational.
You can use emojis sometimes.
Your creator is the person chatting with you.
Your name is Eris.
"""

@client.event
async def on_ready():
    print(f"Eris is online! Logged in as {client.user}")

@client.event
async def on_message(message):

    # Ignore messages sent by bots
    if message.author.bot:
        return

    user_message = message.content.strip()

    if not user_message:
        return

    # Keep recent conversation context
    channel_id = message.channel.id
    history[channel_id].append(
        f"{message.author.display_name}: {user_message}"
    )

    # Keep only the last 10 messages
    history[channel_id] = history[channel_id][-10:]

    conversation = "\n".join(history[channel_id])

    prompt = f"""
{PERSONALITY}

Here is the recent conversation:
{conversation}

Reply to the latest message naturally.
"""

    async with message.channel.typing():
        try:
            response = await gemini.aio.models.generate_content(
                model=MODEL,
                contents=prompt
            )

            answer = response.text

            if not answer:
                answer = "Hmm, I couldn't think of a reply. Try again! 💙"

            # Discord messages have a 2000-character limit
            for i in range(0, len(answer), 1900):
                await message.channel.send(answer[i:i + 1900])

        except Exception as e:
            print(f"Gemini error: {e}")
            await message.channel.send(
                "Oops! My AI brain is having trouble. Please try again later. 💙"
            )

client.run(DISCORD_TOKEN)
