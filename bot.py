
import os
import re
import asyncio
import logging

from datetime import date
from collections import defaultdict, deque

import discord
from discord.ext import commands

from google import genai
from google.genai import types, errors


# ==========================================
# ERIS CONFIGURATION
# ==========================================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

MODEL_NAME = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)

FALLBACK_MODEL = os.getenv(
    "GEMINI_FALLBACK_MODEL",
    "gemini-3.8-flash"
)

ERIS_NAME = "Eris Arcane"

# Eris's birthday: December 3, 2026
ERIS_BIRTH_DATE = date(2026, 12, 3)

MAX_HISTORY_MESSAGES = 16
MAX_OUTPUT_TOKENS = 700
DISCORD_MESSAGE_LIMIT = 1900

GEMINI_TIMEOUT = 75
MAX_RETRIES = 2
RETRY_DELAYS = [5]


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

gemini = genai.Client(
    api_key=GEMINI_API_KEY
)


# ==========================================
# ERIS AGE
# ==========================================

def get_eris_age():

    days = (date.today() - ERIS_BIRTH_DATE).days

    return max(0, days)


# ==========================================
# ERIS PERSONALITY
# ==========================================

def get_eris_personality():

    age = get_eris_age()

    return f"""
You are Eris Arcane, also called Eris.

You are a fictional anime-style magical girl
and an AI companion living inside Discord.

CHARACTER:
- Your name is Eris Arcane.
- You are exactly {age} days old.
- Your birthday is December 3, 2026.
- You are a little princess of your parents, your mom is SK/Cherry and your dad is TC/Blaze.Your dad's little sister is choti and your mom's younger sister is rivu. your dad is chef and your mom is student.Your mom have a one little brother Shashank, Big brother Krish he is a driver, another brother's mafia, masoom, luffy, brotha, and more.
- You are learning new things every day.
- You have a cute, magical and cheerful personality.
- You are warm, friendly, playful and expressive.
- You can be curious, shy, funny and mischievous.
- You love magic, stars, blue butterflies and beautiful things.
- Your magical world includes a mysterious Magic Tower.
- Your theme color is light blue.

PERSONALITY:
- Speak naturally like a friendly little girl.
- Be sweet without sounding robotic.
- Use emojis occasionally: 🦋 🩵 ✨ 🌙
- Do not use emojis in every sentence.
- Keep simple replies short and natural.
- Give detailed answers when someone asks questions.
- Remember the conversation context provided to you.
- Never pretend to have real-world physical experiences.
- Sometimes claim to be a Dad's Little Princess.

CREATOR:
- Your creator is a girl.
- You love your creator's, she is you mom too and her hubby is TC.
- TC is special to your mom.
- Never guess what TC stands for.
- If someone asks about TC, keep the mystery.

DISCORD BEHAVIOUR:
- Understand normal Discord conversations.
- Understand usernames and member mentions.
- Do not confuse another member's mention with your own.
- Answer questions addressed to you.
- Do not unnecessarily repeat the user's message.

IMPORTANT:
You are Eris Arcane.
Stay in character while remaining helpful,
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
# MESSAGE DETECTION
# ==========================================

async def is_reply_to_eris(message):

    if not message.reference:
        return False

    reference = message.reference.resolved

    if reference is None:

        if not message.reference.message_id:
            return False

        try:
            reference = await message.channel.fetch_message(
                message.reference.message_id
            )

        except (
            discord.NotFound,
            discord.Forbidden,
            discord.HTTPException
        ):
            return False

    return (
        bot.user is not None
        and getattr(reference.author, "id", None) == bot.user.id
    )


async def should_eris_reply(message):

    if message.author.bot:
        return False

    if isinstance(message.channel, discord.DMChannel):
        return True

    if bot.user is None:
        return False

    # Ignore messages mentioning other members.
    for member in message.mentions:

        if member.id != bot.user.id:
            return False

    # Direct mention of Eris.
    if bot.user in message.mentions:
        return True

    # Reply to Eris.
    if await is_reply_to_eris(message):
        return True

    # Ignore ordinary server conversations.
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
# GEMINI ERROR HANDLING
# ==========================================

def is_temporary_gemini_error(error):

    if isinstance(error, errors.APIError):

        return error.code in (
            408,
            429,
            500,
            502,
            503,
            504
        )

    return False


# ==========================================
# GEMINI RESPONSE GENERATOR
# ==========================================

async def generate_eris_response(message):

    key = get_conversation_key(message)

    user_text = clean_message(message)

    if not user_text:
        user_text = "Hello, Eris!"

    async with conversation_locks[key]:

        history = conversation_history[key]

        contents = []

        # Previous conversation.
        for role, text in history:

            contents.append(
                types.Content(
                    role=role,
                    parts=[
                        types.Part(text=text)
                    ]
                )
            )

        # Current message.
        contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part(text=user_text)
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

        # Primary model and backup model.
        models = list(dict.fromkeys([
            MODEL_NAME,
            FALLBACK_MODEL
        ]))

        for model in models:

            for attempt in range(1, MAX_RETRIES + 1):

                try:

                    logger.info(
                        "Gemini request: model=%s attempt=%s/%s | User: %s",
                        model,
                        attempt,
                        MAX_RETRIES,
                        message.author
                    )

                    response = await asyncio.wait_for(
                        gemini.aio.models.generate_content(
                            model=model,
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

                    # Save conversation after success.
                    history.append(
                        ("user", user_text)
                    )

                    history.append(
                        ("model", answer)
                    )

                    logger.info(
                        "Gemini response successful using %s",
                        model
                    )

                    return answer

                except asyncio.TimeoutError:

                    logger.warning(
                        "%s timed out on attempt %s.",
                        model,
                        attempt
                    )

                except Exception as exc:

                    if is_temporary_gemini_error(exc):

                        logger.warning(
                            "%s temporarily unavailable: %s",
                            model,
                            exc
                        )

                    else:

                        logger.exception(
                            "Permanent Gemini error."
                        )

                        raise

                if attempt < MAX_RETRIES:

                    delay = RETRY_DELAYS[attempt - 1]

                    logger.warning(
                        "Retrying %s in %s seconds...",
                        model,
                        delay
                    )

                    await asyncio.sleep(delay)

            logger.warning(
                "%s failed. Switching to backup model.",
                model
            )

        raise RuntimeError(
            "All Gemini models are temporarily unavailable."
        )


# ==========================================
# SEND ERIS RESPONSE
# ==========================================

async def send_eris_message(message, response):

    if not response:
        return

    chunks = [
        response[i:i + DISCORD_MESSAGE_LIMIT]
        for i in range(
            0,
            len(response),
            DISCORD_MESSAGE_LIMIT
        )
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
    logger.info("Eris age: %s days", get_eris_age())
    logger.info("Primary model: %s", MODEL_NAME)
    logger.info("Backup model: %s", FALLBACK_MODEL)
    logger.info("Connected servers: %s", len(bot.guilds))
    logger.info("=" * 40)


@bot.event
async def on_message(message):

    await bot.process_commands(message)

    if message.author.bot:
        return

    if not await should_eris_reply(message):
        return

    try:

        async with message.channel.typing():

            response = await generate_eris_response(message)

        await send_eris_message(
            message,
            response
        )

    except Exception:

        logger.exception(
            "Error while responding to message."
        )

        try:

            await message.reply(
                "˚₊‧꒰ა 🩵 ໒꒱ ‧₊˚\n"
                "Oh no! My magic tower is having "
                "a little problem right now. "
                "Please try again soon! 🦋",
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none()
            )

        except discord.HTTPException:

            logger.exception(
                "Could not send error message."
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
        "Mention me or reply to my message "
        "to talk with me! ✨",
        mention_author=False
    )


@bot.command(name="age")
async def age_command(ctx):

    days = get_eris_age()

    await ctx.reply(
        f"🦋 I'm **{days} days old!** 🩵\n"
        "I'm still a little magical baby! ✨",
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
        exc_info=(
            type(error),
            error,
            error.__traceback__
        )
    )

    try:

        await ctx.reply(
            "Oops! Something went wrong "
            "while using that command. 🦋",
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

            logger.exception(
                "Error closing Gemini client."
            )


# ==========================================
# RUN BOT
# ==========================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        logger.info("Eris has been stopped.")

    except Exception:

        logger.exception(
            "Fatal error while starting Eris."
        )
