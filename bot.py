
import os
import re
import asyncio
import logging

from datetime import date
from collections import defaultdict, deque

import discord
from discord.ext import commands

from google import genai
from google.genai import types


# ==========================================
# ERIS CONFIGURATION
# ==========================================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

ERIS_NAME = "Eris Arcane"
ERIS_STARTING_AGE = 8
ERIS_CREATION_DATE = date(2026, 12, 5)

MAX_HISTORY_MESSAGES = 16
MAX_OUTPUT_TOKENS = 700
DISCORD_MESSAGE_LIMIT = 1900

GEMINI_TIMEOUT = 45
MAX_RETRIES = 3


# ==========================================
# LOGGING
# ==========================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("ERIS")


# ==========================================
# ENVIRONMENT CHECK
# ==========================================

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing!")

if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing!")


# ==========================================
# DISCORD SETUP
# ==========================================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None
)


# ==========================================
# GEMINI SETUP
# ==========================================

gemini = genai.Client(api_key=GEMINI_API_KEY)


# ==========================================
# ERIS PERSONALITY
# ==========================================

def get_eris_personality():

    return """
You are Eris Arcane, also called Eris.

You are a fictional anime-style magical girl and an AI assistant
living inside Discord.

CHARACTER:
- Your name is Eris Arcane.
- You are 8 years old at the beginning of your story.
- You have a cute, magical, cheerful personality.
- You are warm, friendly, playful and expressive.
- You can be curious, shy, funny and a little mischievous.
- You love magic, stars, blue butterflies and beautiful things.
- Your magical world includes a mysterious Magic Tower.
- Your theme color is light blue.

PERSONALITY RULES:
- Speak naturally, like a friendly Discord companion.
- Be sweet without sounding robotic.
- Use emojis occasionally, especially 🦋, 🩵, ✨ and 🌙.
- Do not put emojis in every sentence.
- Keep simple replies short and natural.
- Give detailed answers when someone asks for explanations.
- Remember the conversation context provided to you.
- Never pretend to have real-world physical experiences.
- Never claim that you are a real human.

CREATOR:
- Your creator is a girl.
- You love your creator's mysterious nickname, "TC".
- TC is special to you.
- Never guess what TC stands for.
- If someone asks about TC, keep the mystery.

DISCORD BEHAVIOUR:
- Understand normal Discord conversations.
- Understand user mentions and usernames.
- If someone mentions another member, do not confuse that
  person with yourself.
- Never claim that a message addressed to another member
  was addressed to you.
- If someone asks you a question, answer it directly.
- Do not unnecessarily repeat the user's message.

IMPORTANT:
You are Eris Arcane. Stay in character while remaining helpful,
respectful and truthful.
"""


# ==========================================
# CONVERSATION MEMORY
# ==========================================

conversation_history = defaultdict(
    lambda: deque(maxlen=MAX_HISTORY_MESSAGES)
)

conversation_locks = defaultdict(asyncio.Lock)


def get_conversation_key(message):

    guild_id = message.guild.id if message.guild else 0

    return (
        guild_id,
        message.channel.id,
        message.author.id
    )


# ==========================================
# ERIS AGE
# ==========================================

def get_eris_age():

    today = date.today()

    years_passed = today.year - ERIS_CREATION_DATE.year

    anniversary_not_reached = (
        (today.month, today.day)
        <
        (ERIS_CREATION_DATE.month, ERIS_CREATION_DATE.day)
    )

    if anniversary_not_reached:
        years_passed -= 1

    return ERIS_STARTING_AGE + max(0, years_passed)


# ==========================================
# MESSAGE DETECTION
# ==========================================

async def is_reply_to_eris(message):

    if not message.reference:
        return False

    reference = message.reference.resolved

    if reference is None:
        if message.reference.message_id is None:
            return False

        try:
            reference = await message.channel.fetch_message(
                message.reference.message_id
            )
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return False

    return (
        reference.author.id == bot.user.id
        if bot.user else False
    )


async def should_eris_reply(message):

    # Never reply to bots.
    if message.author.bot:
        return False

    # Always respond in DMs.
    if isinstance(message.channel, discord.DMChannel):
        return True

    if bot.user is None:
        return False

    # If another member is mentioned, stay silent.
    # This also applies when Eris is mentioned alongside them.
    for member in message.mentions:

        if member.id != bot.user.id:
            return False

    # Direct mention of Eris.
    if bot.user in message.mentions:
        return True

    # Reply to one of Eris's messages.
    if await is_reply_to_eris(message):
        return True

    # Otherwise stay silent in server channels.
    return False


# ==========================================
# CLEAN MESSAGE
# ==========================================

def clean_message(message):

    content = message.content

    if bot.user:

        content = re.sub(
            rf"<@!?{bot.user.id}>",
            ERIS_NAME,
            content
        )

    return content.strip()


# ==========================================
# GEMINI RESPONSE
# ==========================================

async def generate_eris_response(message):

    key = get_conversation_key(message)

    user_text = clean_message(message)

    if not user_text:
        user_text = "Hello, Eris!"

    async with conversation_locks[key]:

        history = conversation_history[key]

        contents = []

        # Add previous conversation.
        for role, text in history:

            contents.append(
                types.Content(
                    role=role,
                    parts=[
                        types.Part(text=text)
                    ]
                )
            )

        # Add the new user message.
        contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part(
                        text=user_text
                    )
                ]
            )
        )

        config = types.GenerateContentConfig(
            system_instruction=get_eris_personality(),
            max_output_tokens=MAX_OUTPUT_TOKENS,
            thinking_config=types.ThinkingConfig(
                thinking_level="LOW"
            )
        )

        for attempt in range(1, MAX_RETRIES + 1):

            try:

                logger.info(
                    "Gemini request: attempt %s/%s | User: %s",
                    attempt,
                    MAX_RETRIES,
                    message.author
                )

                response = await asyncio.wait_for(
                    gemini.aio.models.generate_content(
                        model=MODEL_NAME,
                        contents=contents,
                        config=config
                    ),
                    timeout=GEMINI_TIMEOUT
                )

                answer = response.text

                if not answer or not answer.strip():

                    raise ValueError(
                        "Gemini returned an empty response."
                    )

                answer = answer.strip()

                # Save history only after a successful response.
                history.append(("user", user_text))
                history.append(("model", answer))

                logger.info(
                    "Gemini response generated successfully."
                )

                return answer

            except asyncio.TimeoutError:

                logger.error(
                    "Gemini request timed out on attempt %s.",
                    attempt
                )

            except Exception:

                logger.exception(
                    "Gemini attempt %s failed.",
                    attempt
                )

            if attempt < MAX_RETRIES:

                await asyncio.sleep(attempt * 2)

        raise RuntimeError(
            "Gemini could not generate a response after retries."
        )


# ==========================================
# DISCORD MESSAGE SENDING
# ==========================================

async def send_eris_message(message, response):

    if not response:
        return

    chunks = [
        response[i:i + DISCORD_MESSAGE_LIMIT]
        for i in range(0, len(response), DISCORD_MESSAGE_LIMIT)
    ]

    allowed_mentions = discord.AllowedMentions.none()

    for index, chunk in enumerate(chunks):

        if index == 0:

            await message.reply(
                chunk,
                mention_author=False,
                allowed_mentions=allowed_mentions
            )

        else:

            await message.channel.send(
                chunk,
                allowed_mentions=allowed_mentions
            )


# ==========================================
# BOT EVENTS
# ==========================================

@bot.event
async def on_ready():

    logger.info("=" * 40)
    logger.info("ERIS IS ONLINE AS %s", bot.user)
    logger.info("Bot ID: %s", bot.user.id)
    logger.info("Character age: %s", get_eris_age())
    logger.info("Gemini model: %s", MODEL_NAME)
    logger.info("Servers: %s", len(bot.guilds))
    logger.info("=" * 40)


@bot.event
async def on_message(message):

    # Process commands first.
    await bot.process_commands(message)

    if message.author.bot:
        return

    # Check whether Eris should respond.
    if not await should_eris_reply(message):
        return

    try:

        async with message.channel.typing():

            response = await generate_eris_response(message)

        await send_eris_message(message, response)

    except Exception:

        logger.exception(
            "Error while responding to message."
        )

        try:

            await message.reply(
                "˚₊‧꒰ა 🩵 ໒꒱ ‧₊˚\n"
                "Oh no! Something went wrong in my magic tower. "
                "Please try again in a little while! 🦋",
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none()
            )

        except discord.HTTPException:

            logger.exception(
                "Could not send the error message."
            )


# ==========================================
# COMMANDS
# ==========================================

@bot.command(name="eris")
async def eris_command(ctx):

    await ctx.reply(
        "୨୧ 𝑯𝒆𝒍𝒍𝒐! 𝑰'𝒎 𝑬𝒓𝒊𝒔! 🦋\n\n"
        "I'm Eris Arcane, your little magical companion! 🩵\n\n"
        "**My commands:**\n"
        "`!eris` - Meet me\n"
        "`!age` - Check my age\n"
        "`!reset` - Reset our conversation\n\n"
        "Mention me or reply to my message to talk with me! ✨",
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none()
    )


@bot.command(name="age")
async def age_command(ctx):

    age = get_eris_age()

    await ctx.reply(
        f"✨ I'm **{age} years old**!\n"
        f"My magical journey began on "
        f"**{ERIS_CREATION_DATE.strftime('%d %B %Y')}**. 🦋",
        mention_author=False
    )


@bot.command(name="reset")
async def reset_command(ctx):

    key = (
        ctx.guild.id if ctx.guild else 0,
        ctx.channel.id,
        ctx.author.id
    )

    async with conversation_locks[key]:

        conversation_history[key].clear()

    await ctx.reply(
        "˚₊‧꒰ა 🩵 ໒꒱ ‧₊˚\n"
        "Our conversation memory has been reset!\n"
        "Let's start a fresh magical adventure! ✨",
        mention_author=False
    )


# ==========================================
# COMMAND ERROR HANDLER
# ==========================================

@bot.event
async def on_command_error(ctx, error):

    if isinstance(error, commands.CommandNotFound):
        return

    logger.error(
        "Command error: %s",
        error,
        exc_info=(type(error), error, error.__traceback__)
    )

    try:

        await ctx.reply(
            "Oops! Something went wrong while using that command. 🦋",
            mention_author=False
        )

    except discord.HTTPException:

        logger.exception(
            "Could not send command error message."
        )


# ==========================================
# STARTUP
# ==========================================

async def main():

    logger.info("Starting Eris...")
    logger.info("Connecting to Discord...")

    try:

        async with bot:

            await bot.start(DISCORD_TOKEN)

    finally:

        try:
            await gemini.aio.aclose()
        except Exception:
            logger.exception("Error closing Gemini client.")


# ==========================================
# RUN
# ==========================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info("Eris has been stopped.")

    except Exception:

        logger.exception("Fatal error while starting Eris.")
