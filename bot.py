
import os
import asyncio
import discord
from google import genai

# =====================================
# ERIS CONFIGURATION
# =====================================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

MODEL = "gemini-3.5-flash-lite"

print("Starting Eris...")

if not DISCORD_TOKEN:
    raise ValueError("DISCORD_TOKEN is missing!")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing!")

# =====================================
# DISCORD SETUP
# =====================================

intents = discord.Intents.default()
intents.message_content = True

client = discord.Client(intents=intents)

# =====================================
# GEMINI SETUP
# =====================================

gemini = genai.Client(api_key=GEMINI_API_KEY)

SYSTEM_PROMPT = """
You are Eris, a cute and magical AI companion.

PERSONALITY:
- Sweet, friendly and intelligent.
- Kind, caring and playful.
- Speak naturally and warmly.
- Enjoy magical stories and friendly conversations.
- Use cute emojis occasionally.
- Be helpful and respectful.
- Never pretend to be human.
"""

# =====================================
# CONVERSATION MEMORY
# =====================================

conversation_history = {}
MAX_HISTORY = 10


# =====================================
# BOT ONLINE
# =====================================

@client.event
async def on_ready():
    print("================================")
    print("ERIS IS ONLINE!")
    print(f"Logged in as: {client.user}")
    print("Waiting for messages...")
    print("================================")


# =====================================
# MESSAGE HANDLER
# =====================================

@client.event
async def on_message(message):

    # Ignore bots
    if message.author.bot:
        return

    # Ignore empty messages
    if not message.content.strip():
        return

    # Check if this is a DM
    is_dm = isinstance(message.channel, discord.DMChannel)

    # Check whether Eris is mentioned
    eris_mentioned = client.user in message.mentions

    # Ignore messages tagging other members
    # unless Eris is also mentioned
    if not is_dm and message.mentions and not eris_mentioned:
        print("Ignored: another member was mentioned.")
        return

    # Allow all normal messages, DMs and Eris mentions
    print(
        f"MESSAGE RECEIVED: "
        f"{message.author}: {message.content}"
    )

    # Remove Eris's mention from the text
    user_message = message.content

    if client.user:
        user_message = user_message.replace(
            f"<@{client.user.id}>", ""
        ).replace(
            f"<@!{client.user.id}>", ""
        ).strip()

    if not user_message:
        user_message = "Hello Eris!"

    # Separate memory for each user in each channel
    memory_key = (message.channel.id, message.author.id)

    if memory_key not in conversation_history:
        conversation_history[memory_key] = []

    history = conversation_history[memory_key]

    async with message.channel.typing():

        for attempt in range(3):

            try:
                print(
                    f"Connecting to Gemini... "
                    f"Attempt {attempt + 1}"
                )

                prompt = (
                    SYSTEM_PROMPT
                    + "\n\nPrevious conversation:\n"
                    + "\n".join(history)
                    + "\n\nUser: "
                    + user_message
                    + "\nEris:"
                )

                response = await gemini.aio.models.generate_content(
                    model=MODEL,
                    contents=prompt
                )

                reply = response.text

                if not reply:
                    reply = "My magic is quiet right now! 💙"

                # Save conversation
                history.append(f"User: {user_message}")
                history.append(f"Eris: {reply}")

                # Keep recent history only
                conversation_history[memory_key] = history[-MAX_HISTORY:]

                # Send response
                for i in range(0, len(reply), 1900):
                    await message.reply(
                        reply[i:i + 1900]
                    )

                print("ERIS REPLIED SUCCESSFULLY!")
                return

            except Exception as error:

                print(f"AI ERROR: {repr(error)}")

                error_text = str(error)

                temporary_error = (
                    "503" in error_text
                    or "UNAVAILABLE" in error_text
                    or "429" in error_text
                    or "RESOURCE_EXHAUSTED" in error_text
                )

                if temporary_error and attempt < 2:
                    print("Gemini is busy. Retrying in 3 seconds...")
                    await asyncio.sleep(3)
                    continue

                try:
                    await message.reply(
                        "Oops! My magical servers are a little busy. "
                        "Please try again! 💙"
                    )
                except Exception as discord_error:
                    print(
                        f"DISCORD ERROR: {repr(discord_error)}"
                    )

                return


# =====================================
# START ERIS
# =====================================

client.run(DISCORD_TOKEN)
