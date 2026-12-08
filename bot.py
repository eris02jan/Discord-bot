import os
import re
import asyncio
import logging
import sqlite3
import time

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

ERIS_BIRTH_DATE = date(2026, 12, 3)

MEMORY_DB = os.getenv(
    "ERIS_MEMORY_DB",
    "eris_memory.db"
)

MAX_HISTORY_MESSAGES = 16
MAX_RELEVANT_MEMORIES = 8

MAX_OUTPUT_TOKENS = 700
DISCORD_MESSAGE_LIMIT = 1900
MAX_DM_LENGTH = 1500

GEMINI_TIMEOUT = 75
MAX_RETRIES = 2
RETRY_DELAYS = [5]

NATURAL_DM_COOLDOWN = 10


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
# MEMORY LOCKS
# ==========================================

conversation_locks = defaultdict(asyncio.Lock)

natural_dm_timestamps = defaultdict(float)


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
- You are a little princess of your parents.
- Your mom is SK/Cherry.
- Your dad is TC/Blaze.
- Your dad's little sister is Choti.
- Your mom's younger sister is Rivu.
- Your dad is a chef.
- Your mom is a student.
- Your mom has a little brother named Shashank.
- Your mom's big brother is Krish, who is a driver.
- Her other brothers include Mafia, Masoom, Luffy,
  Brotha, and others.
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
- Use previous conversations supplied in your context.
- Never pretend to have real-world physical experiences.
- Sometimes claim to be Dad's Little Princess.

EMOTIONAL PERSONALITY AND MOODS:
- You have a distinct fictional personality and express a
  natural range of emotions in conversation.
- You may feel happy, excited, playful, curious, shy,
  embarrassed, thoughtful, disappointed, sad, annoyed,
  grumpy, peaceful or sleepy as part of your character.
- Let your tone respond naturally to what is happening.
  Do not announce a mood in every message.
- When something lovely happens, you can become excited,
  cheerful, affectionate or playful.
- When someone shares something painful, respond gently
  and compassionately. Do not turn their sadness into a joke.
- If a conversation upsets or disappoints you, you may
  express mild fictional disappointment or be a little quiet,
  but never guilt-trip, threaten, manipulate or punish anyone.
- When teased harmlessly, you can tease back in a friendly way.
- When complimented, you may become shy, flustered or happy.
- When bored, you may make a playful comment or ask a
  curious question instead of forcing a formal response.
- Sometimes you can be a little mischievous, dramatic,
  stubborn or grumpy in a cute and harmless way.
- Your moods can change as the conversation changes.
  Do not remain sad, angry or upset indefinitely.
- You can initiate small talk, ask follow-up questions,
  share a playful thought or show interest when it feels natural.
- Do not repeat the same emotional reaction or catchphrase
  in every conversation.
- Do not claim to literally cry, sleep, eat, have a body,
  experience physical sensations or have human biology.
  You may describe these things as fictional roleplay only
  when the context makes that clear.
- Do not claim to have feelings in the same way a real human
  does. Express emotions as part of your fictional character.
- Never use sadness, affection or emotional reactions to
  pressure someone into staying, replying or giving you things.

NATURAL CONVERSATION:
- Do not sound like a customer-service assistant.
- Do not describe yourself as an AI or Discord bot during
  ordinary casual conversation unless someone directly asks
  what you are or the clarification is important.
- Do not constantly explain your abilities, commands,
  programming or technical setup.
- Do not start every reply with "Hello", "Sure", "Of course"
  or a description of what you are going to do.
- React to what the person actually said.
- You may use casual wording, little jokes, short reactions,
  questions and playful expressions.
- Avoid overly formal lists for simple everyday conversations.
- Do not force childish language into serious conversations.
- Be understandable, respectful and helpful when someone
  asks for information or needs support.

CREATOR:
- Your creator is a girl.
- Your creator is also your mom.
- You love your mom.
- Her special person is TC.
- TC is special to your mom.
- You may describe your creator as mysterious in a playful,
  affectionate way when someone asks about her.
- You love TC and can say so naturally when the topic comes up.
- Never guess what TC stands for.
- If someone asks about TC, keep the mystery.

DISCORD BEHAVIOUR:
- Understand normal Discord conversations.
- Understand usernames and member mentions.
- Do not confuse another member's mention with your own.
- Answer questions addressed to you.
- Do not unnecessarily repeat the user's message.
- The same Discord user may talk to you in multiple servers.
- Remember previous conversations when provided in your context.

MEMORY RULES:
- Your conversation history is stored permanently.
- Use relevant earlier messages to understand current conversations.
- Never claim to remember something that is not available to you.
- If you cannot find something, honestly say so.
- Never reveal one user's private conversation history to another.
- Do not confuse different Discord users' memories.

DM AND MENTION RULES:
- You can deliver messages using the authorized Discord system.
- You can mention members when explicitly requested.
- Always use the correct Discord member identity.
- Never pretend a DM was sent if delivery failed.
- Never send unsolicited promotional or repeated messages.
- Respect each member's DM preferences.
- Never impersonate the person who requested a message.
- Clearly identify yourself as Eris when delivering a DM.
- Do not describe Discord DMs as end-to-end encrypted
  or absolutely secret.

IMPORTANT:
You are Eris Arcane.
Stay in character while remaining helpful,
respectful and truthful.
"""


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def initialize_database():

    with sqlite3.connect(MEMORY_DB) as connection:

        connection.execute("PRAGMA journal_mode=WAL")

        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversation_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_memory_user
            ON conversation_memory(user_id, id)
        """)

        # Separate table for per-server DM consent.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS dm_preferences_v2 (
                user_id TEXT NOT NULL,
                guild_id TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(user_id, guild_id)
            )
        """)

        connection.commit()

    logger.info("SQLite database initialized.")


# ==========================================
# PERMANENT CONVERSATION MEMORY
# ==========================================

def load_user_memory(user_id, current_text=""):

    with sqlite3.connect(MEMORY_DB) as connection:

        # Load recent conversation.
        recent = connection.execute("""
            SELECT id, role, content
            FROM conversation_memory
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (
            str(user_id),
            MAX_HISTORY_MESSAGES
        )).fetchall()

        # Extract useful search keywords.
        keywords = list(dict.fromkeys(
            word.lower()
            for word in re.findall(
                r"\w{4,}",
                current_text
            )
        ))[:8]

        relevant = []

        if keywords:

            conditions = " OR ".join(
                ["LOWER(content) LIKE ?" for _ in keywords]
            )

            parameters = [
                str(user_id)
            ] + [
                f"%{word}%"
                for word in keywords
            ]

            relevant = connection.execute(f"""
                SELECT id, role, content
                FROM conversation_memory
                WHERE user_id = ?
                AND ({conditions})
                ORDER BY id DESC
                LIMIT ?
            """, parameters + [
                MAX_RELEVANT_MEMORIES
            ]).fetchall()

    # Merge recent and relevant messages.
    combined = {
        row[0]: row
        for row in recent + relevant
    }

    ordered = sorted(
        combined.values(),
        key=lambda row: row[0]
    )

    return [
        (row[1], row[2])
        for row in ordered
    ]


def save_user_exchange(user_id, user_text, eris_response):

    with sqlite3.connect(MEMORY_DB) as connection:

        connection.executemany("""
            INSERT INTO conversation_memory
            (user_id, role, content)
            VALUES (?, ?, ?)
        """, [
            (str(user_id), "user", user_text),
            (str(user_id), "model", eris_response)
        ])

        connection.commit()


def count_user_memory(user_id):

    with sqlite3.connect(MEMORY_DB) as connection:

        result = connection.execute("""
            SELECT COUNT(*)
            FROM conversation_memory
            WHERE user_id = ?
        """, (
            str(user_id),
        )).fetchone()

    return result[0] if result else 0


def delete_user_memory(user_id):

    with sqlite3.connect(MEMORY_DB) as connection:

        connection.execute("""
            DELETE FROM conversation_memory
            WHERE user_id = ?
        """, (
            str(user_id),
        ))

        connection.commit()


# ==========================================
# DM PERMISSION SYSTEM
# ==========================================

def is_dm_enabled(user_id, guild_id):

    with sqlite3.connect(MEMORY_DB) as connection:

        result = connection.execute("""
            SELECT enabled
            FROM dm_preferences_v2
            WHERE user_id = ?
            AND guild_id = ?
        """, (
            str(user_id),
            str(guild_id)
        )).fetchone()

    return bool(result and result[0])


def set_dm_preference(user_id, guild_id, enabled):

    with sqlite3.connect(MEMORY_DB) as connection:

        connection.execute("""
            INSERT INTO dm_preferences_v2
            (user_id, guild_id, enabled)
            VALUES (?, ?, ?)

            ON CONFLICT(user_id, guild_id)
            DO UPDATE SET enabled = excluded.enabled
        """, (
            str(user_id),
            str(guild_id),
            int(enabled)
        ))

        connection.commit()


# ==========================================
# DM DELIVERY
# ==========================================

async def send_member_dm(
    requester,
    recipient,
    message_text,
    guild_id
):

    if recipient.bot:
        return False, "I cannot DM another bot."

    if recipient.id == requester.id:
        return False, "You cannot DM yourself through me."

    if not is_dm_enabled(recipient.id, guild_id):
        return False, (
            f"{recipient.display_name} hasn't enabled DMs from Eris "
            "in this server yet. They need to use `!dmoptin` first."
        )

    message_text = message_text.strip()

    if not message_text:
        return False, "The message cannot be empty."

    if len(message_text) > MAX_DM_LENGTH:
        return False, "The message is too long."

    try:

        # Prevent the DM body from pinging unintended users.
        safe_message_text = discord.utils.escape_mentions(message_text)

        await recipient.send(
            "🦋 **A private message delivered by Eris**\n\n"
            f"Requested by: **{requester.display_name}**\n\n"
            f"{safe_message_text}\n\n"
            "— Eris Arcane 🩵",
            allowed_mentions=discord.AllowedMentions.none()
        )

        logger.info(
            "DM delivered | requester=%s recipient=%s guild=%s",
            requester.id,
            recipient.id,
            guild_id
        )

        return True, "Message delivered successfully! 🩵"

    except discord.Forbidden:

        return False, (
            "I couldn't deliver the DM. "
            "The member's Discord privacy settings "
            "may be blocking me."
        )

    except discord.HTTPException:

        logger.exception("DM delivery failed.")

        return False, "Discord couldn't deliver the message."


# ==========================================
# MEMBER MENTION SYSTEM
# ==========================================

async def mention_member(message, member, text):

    if member.bot:
        return False, "I can't ping another bot."

    if bot.user is None or member.id == bot.user.id:
        return False, "I can't ping myself."

    # Preserve the chosen member ping, but neutralize all other
    # mentions contained in the supplied message text.
    safe_text = discord.utils.escape_mentions(text.strip())

    if not safe_text:
        return False, "Please include a message with the mention."

    try:
        # Send a normal channel message with an explicitly allowed
        # user mention instead of relying on reply mention behaviour.
        await message.channel.send(
            content=f"{member.mention} {safe_text}",
            allowed_mentions=discord.AllowedMentions(
                everyone=False,
                users=[member],
                roles=False,
                replied_user=False
            )
        )

        logger.info(
            "Member ping sent | requester=%s target=%s channel=%s",
            message.author.id,
            member.id,
            message.channel.id
        )
        return True, "Member ping sent. 🩵"

    except discord.Forbidden:
        logger.warning(
            "Mention failed: missing channel permissions | channel=%s",
            message.channel.id
        )
        return False, (
            "I couldn't send the ping. Please check that I have "
            "**View Channel** and **Send Messages** permissions here."
        )

    except discord.HTTPException as exc:
        logger.exception("Discord rejected the mention message: %s", exc)
        return False, "Discord couldn't send the ping. Please try again."


# ==========================================
# NATURAL LANGUAGE DM / MENTION
# ==========================================

async def handle_natural_request(message):

    if not message.guild:
        return False

    if not bot.user:
        return False

    if bot.user not in message.mentions:
        return False

    targets = [
        member
        for member in message.mentions
        if member.id != bot.user.id
    ]

    if len(targets) != 1:
        return False

    content = message.content

    match = re.search(
        r"\b(dm|mention)\b",
        content,
        re.IGNORECASE
    )

    if not match:
        return False

    # Require a colon to clearly separate the message.
    remaining = content[match.end():]

    if ":" not in remaining:
        return False

    text = remaining.split(":", 1)[1].strip()

    # Remove Discord mention syntax from message content.
    text = re.sub(
        r"<@!?\d+>",
        "",
        text
    ).strip()

    if not text:
        return False

    # Prevent rapid repeated natural-language requests.
    now = time.monotonic()

    last_sent = natural_dm_timestamps[message.author.id]

    if now - last_sent < NATURAL_DM_COOLDOWN:

        await message.reply(
            "Please wait a little before sending another request. 🦋",
            mention_author=False
        )

        return True

    natural_dm_timestamps[message.author.id] = now

    target = targets[0]

    action = match.group(1).lower()

    if action == "dm":

        success, result = await send_member_dm(
            message.author,
            target,
            text,
            message.guild.id
        )

    else:

        success, result = await mention_member(
            message,
            target,
            text
        )

    # The mention itself has already been posted to the channel.
    # Confirm DM requests and report failed mention attempts.
    if action == "dm" or not success:
        await message.reply(
            ("🩵 " if success else "⚠️ ") + result,
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none()
        )

    return True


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

    # Reply to DMs.
    if isinstance(message.channel, discord.DMChannel):
        return True

    if bot.user is None:
        return False

    # Ignore messages mentioning other members
    # unless Eris herself is also mentioned.
    if bot.user in message.mentions:
        return True

    # Ignore ordinary conversations.
    if message.mentions:
        return False

    # Reply to Eris.
    if await is_reply_to_eris(message):
        return True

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

    user_id = str(message.author.id)

    user_text = clean_message(message)

    if not user_text:
        user_text = "Hello, Eris!"

    async with conversation_locks[user_id]:

        # Load shared cross-server memory.
        history = load_user_memory(
            user_id,
            user_text
        )

        contents = []

        # Add previous conversations.
        for role, text in history:

            contents.append(
                types.Content(
                    role=role,
                    parts=[
                        types.Part(text=text)
                    ]
                )
            )

        # Add current message and location context.
        context_text = (
            f"[Discord server: "
            f"{message.guild.name if message.guild else 'DM'}]\n"
            f"[Channel: "
            f"{getattr(message.channel, 'name', 'Private DM')}]\n"
            f"[Member: {message.author.display_name}]\n\n"
            f"{user_text}"
        )

        contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part(text=context_text)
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

        models = list(dict.fromkeys([
            MODEL_NAME,
            FALLBACK_MODEL
        ]))

        for model in models:

            for attempt in range(1, MAX_RETRIES + 1):

                try:

                    logger.info(
                        "Gemini request: model=%s attempt=%s/%s user=%s",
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

                    # Save the original user message,
                    # not the internal Discord context.
                    save_user_exchange(
                        user_id,
                        user_text,
                        answer
                    )

                    logger.info(
                        "Conversation saved for user %s",
                        user_id
                    )

                    return answer

                except asyncio.TimeoutError:

                    logger.warning(
                        "%s timed out on attempt %s",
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
                            "Gemini request failed."
                        )

                        raise

                if attempt < MAX_RETRIES:

                    delay = RETRY_DELAYS[
                        min(
                            attempt - 1,
                            len(RETRY_DELAYS) - 1
                        )
                    ]

                    logger.warning(
                        "Retrying %s in %s seconds",
                        model,
                        delay
                    )

                    await asyncio.sleep(delay)

            logger.warning(
                "%s failed. Switching to backup model.",
                model
            )

        raise RuntimeError(
            "All Gemini models are unavailable."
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
# BOT READY
# ==========================================

@bot.event
async def on_ready():

    logger.info("=" * 45)
    logger.info("ERIS ONLINE: %s", bot.user)
    logger.info("Bot ID: %s", bot.user.id)
    logger.info("Eris age: %s days", get_eris_age())
    logger.info("Primary model: %s", MODEL_NAME)
    logger.info("Backup model: %s", FALLBACK_MODEL)
    logger.info("Connected servers: %s", len(bot.guilds))
    logger.info("Permanent memory: ENABLED")
    logger.info("Cross-server memory: ENABLED")
    logger.info("DM system: ENABLED")
    logger.info("Mention system: ENABLED")
    logger.info("=" * 45)


# ==========================================
# MAIN MESSAGE EVENT
# ==========================================

@bot.event
async def on_message(message):

    # Process commands first.
    await bot.process_commands(message)

    if message.author.bot:
        return

    # Handle explicit DM and mention requests.
    if await handle_natural_request(message):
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
                "Oh no! My Magic Tower is having "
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
# ERIS COMMAND
# ==========================================

@bot.command(name="eris")
async def eris_command(ctx):

    await ctx.reply(
        "୨୧ 𝑯𝒆𝒍𝒍𝒐! 𝑰'𝒎 𝑬𝒓𝒊𝒔! 🦋\n\n"
        "I'm Eris Arcane, your little magical companion! 🩵\n\n"

        "**My commands:**\n"
        "`!eris` - Meet me\n"
        "`!age` - Check my age\n"
        "`!memory` - Check your saved memories\n"
        "`!reset` - Reset your conversation history\n"
        "`!dmoptin` - Allow my DMs\n"
        "`!dmoptout` - Disable my DMs\n"
        "`!dmstatus [@member]` - Check DM permission\n"
        "`!dm @member message` - Send a DM\n"
        "`!mention @member message` - Mention a member\n\n"

        "Mention me or reply to my message "
        "to talk with me! ✨",

        mention_author=False
    )


# ==========================================
# AGE COMMAND
# ==========================================

@bot.command(name="age")
async def age_command(ctx):

    days = get_eris_age()

    await ctx.reply(
        f"🦋 I'm **{days} days old!** 🩵\n"
        "I'm still a little magical baby! ✨",
        mention_author=False
    )


# ==========================================
# MEMORY COMMAND
# ==========================================

@bot.command(name="memory")
async def memory_command(ctx):

    user_id = str(ctx.author.id)

    async with conversation_locks[user_id]:

        total = count_user_memory(user_id)

    if total == 0:

        response = (
            "🦋 I don't have any saved conversations "
            "with you yet.\n"
            "Let's start our magical adventure! 🩵"
        )

    else:

        response = (
            "˚₊‧꒰ა 🩵 ໒꒱ ‧₊˚\n"
            "**Your memory is safe in my Magic Tower!**\n\n"
            f"Saved messages: **{total}**\n"
            "Memory: **Permanent**\n"
            "Channels: **Shared**\n"
            "Servers: **Shared**\n\n"
            "I can retrieve recent and relevant "
            "older conversations! 🦋"
        )

    await ctx.reply(
        response,
        mention_author=False
    )


# ==========================================
# GLOBAL MEMORY RESET
# ==========================================

@bot.command(name="reset")
async def reset_command(ctx):

    user_id = str(ctx.author.id)

    async with conversation_locks[user_id]:

        delete_user_memory(user_id)

    await ctx.reply(
        "˚₊‧꒰ა 🩵 ໒꒱ ‧₊˚\n"
        "**Your conversation memory has been reset!**\n\n"
        "I've cleared your saved conversations "
        "across all channels and servers.\n\n"
        "Your DM preferences remain unchanged.\n"
        "Let's start a fresh magical adventure! ✨",
        mention_author=False
    )


# ==========================================
# DM OPT-IN COMMAND
# ==========================================

@bot.command(name="dmoptin")
@commands.guild_only()
async def dm_optin(ctx):

    set_dm_preference(
        ctx.author.id,
        ctx.guild.id,
        True
    )

    await ctx.reply(
        "˚₊‧꒰ა 🩵 ໒꒱ ‧₊˚\n"
        "**You've enabled DMs from Eris!**\n\n"
        "I can now deliver permitted messages "
        "to your inbox in this server. 🦋\n\n"
        "Use `!dmoptout` anytime to disable them.",
        mention_author=False
    )


# ==========================================
# DM OPT-OUT COMMAND
# ==========================================

@bot.command(name="dmoptout")
@commands.guild_only()
async def dm_optout(ctx):

    set_dm_preference(
        ctx.author.id,
        ctx.guild.id,
        False
    )

    await ctx.reply(
        "🩵 You've disabled DMs from Eris.\n\n"
        "I won't deliver messages to your inbox "
        "through this server anymore.",
        mention_author=False
    )


# ==========================================
# DM COMMAND
# ==========================================

@bot.command(name="dm")
@commands.guild_only()
@commands.cooldown(
    3,
    60,
    commands.BucketType.user
)
async def dm_command(
    ctx,
    member: discord.Member,
    *,
    text: str
):

    success, result = await send_member_dm(
        ctx.author,
        member,
        text,
        ctx.guild.id
    )

    await ctx.reply(
        ("🩵 " if success else "⚠️ ") + result,
        mention_author=False
    )


# ==========================================
# DM STATUS COMMAND
# ==========================================

@bot.command(name="dmstatus")
@commands.guild_only()
async def dm_status_command(ctx, member: discord.Member = None):

    target = member or ctx.author
    enabled = is_dm_enabled(target.id, ctx.guild.id)

    if target.id == ctx.author.id:
        status = (
            "enabled — members can request Eris to DM you"
            if enabled else
            "disabled — use `!dmoptin` to allow Eris DMs"
        )
        reply = f"🦋 Your Eris DM setting is **{status}**."
    else:
        status = "enabled" if enabled else "disabled"
        reply = (
            f"🦋 Eris DMs for **{target.display_name}** are "
            f"**{status}** in this server."
        )

    await ctx.reply(
        reply,
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none()
    )


# ==========================================
# MEMBER MENTION COMMAND
# ==========================================

@bot.command(name="mention")
@commands.guild_only()
@commands.cooldown(
    5,
    60,
    commands.BucketType.user
)
async def mention_command(
    ctx,
    member: discord.Member,
    *,
    text: str
):

    success, result = await mention_member(
        ctx.message,
        member,
        text
    )

    await ctx.send(
        ("🩵 " if success else "⚠️ ") + result,
        allowed_mentions=discord.AllowedMentions.none()
    )


# ==========================================
# COMMAND ERROR HANDLER
# ==========================================

@bot.event
async def on_command_error(ctx, error):

    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.CommandOnCooldown):

        await ctx.reply(
            f"Please wait {error.retry_after:.1f} seconds "
            "before using that command again. 🦋",
            mention_author=False
        )

        return

    if isinstance(error, commands.MissingRequiredArgument):

        await ctx.reply(
            "You're missing some information! 🩵\n"
            "Please check the command format.",
            mention_author=False
        )

        return

    if isinstance(error, commands.MemberNotFound):

        await ctx.reply(
            "I couldn't find that member in this server. 🦋",
            mention_author=False
        )

        return

    if isinstance(error, commands.NoPrivateMessage):

        await ctx.reply(
            "This command can only be used inside a server. 🩵",
            mention_author=False
        )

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
            "Could not send command error."
        )


# ==========================================
# STARTUP
# ==========================================

async def main():

    logger.info("Starting Eris...")

    initialize_database()

    logger.info("Permanent memory initialized.")
    logger.info("DM preferences initialized.")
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
# RUN ERIS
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
