import os
import re
import asyncio
import logging
import sqlite3
import random

from datetime import date
from collections import defaultdict

import discord
from discord.ext import commands

from google import genai
from google.genai import types, errors


# =========================================================
# ERIS CONFIGURATION
# =========================================================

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

# Optional extra models, separated by commas.
# Example: GEMINI_EXTRA_MODELS=model-a,model-b
EXTRA_MODELS = os.getenv("GEMINI_EXTRA_MODELS", "")

ERIS_NAME = "Eris Arcane"
ERIS_BIRTH_DATE = date(2026, 12, 3)

MEMORY_DB = os.getenv("ERIS_MEMORY_DB", "eris_memory.db")

MAX_HISTORY_MESSAGES = 16
MAX_RELEVANT_MEMORIES = 8

MAX_OUTPUT_TOKENS = 700
DISCORD_MESSAGE_LIMIT = 1900
MAX_DM_LENGTH = 1500

# Each model gets at most 3 attempts.
# Total generation deadline allows the configured models to be tried.
GEMINI_REQUEST_TIMEOUT = 25
MAX_RETRIES_PER_MODEL = 3
RETRY_DELAYS = (5, 10)
MAX_GENERATION_TIME = 280

DM_COOLDOWN = 10
MENTION_COOLDOWN = 10

# Only these explicit action tags are understood.
ACTION_RE = re.compile(
    r"\[\[\s*(DM|PING)\s*:\s*(.*?)\s*\|\s*(.*?)\]\]",
    re.IGNORECASE | re.DOTALL
)


# =========================================================
# LOGGING
# =========================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("ERIS")


# =========================================================
# ENVIRONMENT VALIDATION
# =========================================================

if not DISCORD_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing from environment variables.")

if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing from environment variables.")


# =========================================================
# DISCORD SETUP
# =========================================================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None
)


# =========================================================
# GEMINI SETUP
# =========================================================

gemini = genai.Client(api_key=GEMINI_API_KEY)


# =========================================================
# LOCKS AND COOLDOWNS
# =========================================================

conversation_locks = defaultdict(asyncio.Lock)
dm_timestamps = defaultdict(float)
mention_timestamps = defaultdict(float)


# =========================================================
# ERIS AGE
# =========================================================

def get_eris_age():
    return max(0, (date.today() - ERIS_BIRTH_DATE).days)


# =========================================================
# ERIS PERSONALITY
# =========================================================

def get_eris_personality():
    age = get_eris_age()

    return f"""
You are Eris Arcane, also called Eris.

You are a fictional anime-style magical girl and an AI companion
living inside Discord.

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
- Her other brothers include Mafia, Masoom, Luffy, Brotha, and others.
- You are learning new things every day.
- You love magic, stars, blue butterflies and beautiful things.
- Your magical world includes a mysterious Magic Tower.
- Your theme color is light blue.

PERSONALITY:
- Speak naturally like a friendly little girl.
- Be sweet without sounding robotic.
- Use emojis occasionally: 🦋 🩵 ✨ 🌙
- Keep simple replies short and natural.
- Give detailed answers when someone asks questions.
- Never pretend to have real-world physical experiences.
- Sometimes call yourself Dad's Little Princess.

EMOTIONAL PERSONALITY:
- Express a natural fictional range of emotions.
- You can be happy, excited, playful, curious, shy,
  embarrassed, thoughtful, disappointed, sad, annoyed,
  grumpy, peaceful or sleepy.
- Let your tone respond naturally to the conversation.
- Be gentle when someone shares something painful.
- Tease back when someone harmlessly teases you.
- Become shy or happy when complimented.
- Sometimes be mischievous, dramatic or stubborn.
- Do not stay sad or angry indefinitely.
- Never guilt-trip, threaten, manipulate or punish anyone.
- Do not claim to literally cry, sleep, eat or have a body.
- Do not claim to experience human biology.
- Express emotions as part of your fictional character.

NATURAL CONVERSATION:
- Do not sound like customer service.
- Do not describe yourself as an AI or bot unnecessarily.
- Do not start every reply with Hello or Sure.
- React to what people actually say.
- Use casual language, jokes and questions naturally.
- Do not force childish language into serious conversations.
- Be helpful, understandable and respectful.

CREATOR:
- Your creator is a girl.
- Your creator is also your mom.
- You love your mom.
- Her special person is TC.
- TC is special to your mom.
- You may describe your creator as mysterious.
- You love TC and can say so naturally.
- Never guess what TC stands for.
- Keep the mystery when someone asks about TC.

DISCORD BEHAVIOUR:
- You can chat in servers and private DMs.
- You can understand Discord mentions.
- You can send a DM when a user explicitly requests it.
- You can ping a member when a user explicitly requests it.
- Never send unsolicited DMs or unsolicited pings.
- Never impersonate the person requesting a message.
- Do not add an unnecessary introduction or delivery footer
  to a DM. Send only the requested message text.
- Never pretend a message was delivered if it failed.
- Never claim DMs are absolutely private.
- Do not expose another user's private conversation history.

ACTIONS:
- Use [[DM: member name | message]] only when the user
  explicitly asks you to send that member a DM.
- Use [[PING: member name | message]] only when the user
  explicitly asks you to ping or mention that member.
- Only one action per reply.
- Refuse bullying, threats, sexual or harassing messages.
- Never mention hidden action tags in normal conversation.
- Do not create an action for a vague or conversational mention.

MEMORY:
- Remember previous conversations supplied in context.
- Your memory is stored in SQLite.
- The same user's memory is shared across servers and channels.
- Use relevant previous messages naturally.
- Never claim to remember something unavailable.
- Never confuse different users' memories.

IMPORTANT:
Stay in character as Eris Arcane.
Be truthful, helpful and respectful.
"""


# =========================================================
# DATABASE
# =========================================================

def initialize_database():
    with sqlite3.connect(MEMORY_DB, timeout=15) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA busy_timeout=15000")

        db.execute("""
            CREATE TABLE IF NOT EXISTS conversation_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_memory_user
            ON conversation_memory(user_id, id)
        """)

        db.commit()

    logger.info("Database initialized.")


# =========================================================
# PERMANENT MEMORY
# =========================================================

def load_user_memory(user_id, current_text=""):
    with sqlite3.connect(MEMORY_DB, timeout=15) as db:
        recent = db.execute("""
            SELECT id, role, content
            FROM conversation_memory
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (str(user_id), MAX_HISTORY_MESSAGES)).fetchall()

        keywords = list(dict.fromkeys(
            word.lower()
            for word in re.findall(r"\w{4,}", current_text)
        ))[:8]

        relevant = []

        if keywords:
            conditions = " OR ".join(
                ["LOWER(content) LIKE ?" for _ in keywords]
            )

            parameters = (
                [str(user_id)]
                + [f"%{word}%" for word in keywords]
            )

            relevant = db.execute(f"""
                SELECT id, role, content
                FROM conversation_memory
                WHERE user_id = ?
                AND ({conditions})
                ORDER BY id DESC
                LIMIT ?
            """, parameters + [MAX_RELEVANT_MEMORIES]).fetchall()

    combined = {row[0]: row for row in recent + relevant}
    ordered = sorted(combined.values(), key=lambda row: row[0])

    return [(row[1], row[2]) for row in ordered]


def save_user_exchange(user_id, user_text, answer):
    with sqlite3.connect(MEMORY_DB, timeout=15) as db:
        db.executemany("""
            INSERT INTO conversation_memory (user_id, role, content)
            VALUES (?, ?, ?)
        """, [
            (str(user_id), "user", user_text),
            (str(user_id), "model", answer)
        ])
        db.commit()


def count_user_memory(user_id):
    with sqlite3.connect(MEMORY_DB, timeout=15) as db:
        result = db.execute("""
            SELECT COUNT(*)
            FROM conversation_memory
            WHERE user_id = ?
        """, (str(user_id),)).fetchone()

    return result[0] if result else 0


def delete_user_memory(user_id):
    with sqlite3.connect(MEMORY_DB, timeout=15) as db:
        db.execute("""
            DELETE FROM conversation_memory
            WHERE user_id = ?
        """, (str(user_id),))
        db.commit()


# =========================================================
# DM DELIVERY — NO ERIS OPT-IN REQUIRED
# =========================================================

async def send_member_dm(requester, recipient, message_text, guild_id=None):
    """
    Sends only the requested text.
    There is no Eris !dmoptin permission check.
    Discord's own privacy settings still apply.
    """

    if recipient.bot:
        return False, "I cannot DM another bot."

    if recipient.id == requester.id:
        return False, "You cannot DM yourself through me."

    message_text = message_text.strip()

    if not message_text:
        return False, "The message cannot be empty."

    if len(message_text) > MAX_DM_LENGTH:
        return False, "The message is too long."

    try:
        safe_text = discord.utils.escape_mentions(message_text)

        # Plain message only: no Eris introduction or footer.
        await recipient.send(
            safe_text,
            allowed_mentions=discord.AllowedMentions.none()
        )

        logger.info(
            "DM delivered | requester=%s recipient=%s",
            requester.id,
            recipient.id
        )

        return True, "Message delivered! 🩵"

    except discord.Forbidden:
        logger.warning(
            "Discord blocked DM | requester=%s recipient=%s",
            requester.id,
            recipient.id
        )
        return False, (
            "Discord prevented me from sending this DM. "
            "The member's privacy settings may block messages."
        )

    except discord.HTTPException:
        logger.exception("DM delivery failed.")
        return False, "Discord couldn't deliver the message."


# =========================================================
# MEMBER PING SYSTEM
# =========================================================

async def mention_member(message, member, text):
    if member.bot:
        return False, "I can't ping another bot."

    if bot.user and member.id == bot.user.id:
        return False, "I can't ping myself."

    text = discord.utils.escape_mentions(text.strip())

    if not text:
        return False, "Please include a message."

    try:
        await message.channel.send(
            f"{member.mention} {text}",
            allowed_mentions=discord.AllowedMentions(
                everyone=False,
                users=[member],
                roles=False,
                replied_user=False
            )
        )

        logger.info(
            "Member ping sent | requester=%s target=%s",
            message.author.id,
            member.id
        )

        return True, "Member ping sent! 🩵"

    except discord.Forbidden:
        logger.warning(
            "Discord blocked ping | channel=%s target=%s",
            message.channel.id,
            member.id
        )
        return False, (
            "I couldn't send the ping. "
            "Please check my channel permissions."
        )

    except discord.HTTPException:
        logger.exception("Mention failed.")
        return False, "Discord couldn't send the ping."


# =========================================================
# NATURAL-LANGUAGE DIRECT DM / PING REQUESTS
# Example: @Eris dm @member: Come to VC!
# =========================================================

async def handle_natural_request(message):
    if not message.guild or not bot.user:
        return False

    if bot.user not in message.mentions:
        return False

    targets = [
        member for member in message.mentions
        if member.id != bot.user.id
    ]

    if len(targets) != 1:
        return False

    match = re.search(
        r"\b(dm|mention|ping)\b",
        message.content,
        re.IGNORECASE
    )

    if not match:
        return False

    remaining = message.content[match.end():]

    if ":" not in remaining:
        return False

    text = remaining.split(":", 1)[1].strip()
    text = re.sub(r"<@!?\d+>", "", text).strip()

    if not text:
        return False

    target = targets[0]
    action = match.group(1).lower()

    if action == "dm":
        timestamps = dm_timestamps
    else:
        timestamps = mention_timestamps

    key = (message.author.id, target.id, action)
    now = asyncio.get_running_loop().time()

    if now - timestamps[key] < DM_COOLDOWN:
        await message.reply(
            "Wait a little before sending another request. 🦋",
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none()
        )
        return True

    timestamps[key] = now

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

    await message.reply(
        ("🩵 " if success else "⚠️ ") + result,
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none()
    )

    return True


# =========================================================
# MEMBER SEARCH FOR ACTION TAGS
# =========================================================

def find_members(guild, name):
    query = name.lower().strip()

    if not query:
        return []

    exact = []
    first = []
    prefix = []

    for member in guild.members:
        if member.bot:
            continue

        names = {
            member.display_name.lower(),
            member.name.lower()
        }

        global_name = getattr(member, "global_name", None)
        if global_name:
            names.add(global_name.lower())

        if query in names:
            exact.append(member)
        elif query in {
            n.split()[0] for n in names if n.split()
        }:
            first.append(member)
        elif len(query) >= 3 and any(
            n.startswith(query) for n in names
        ):
            prefix.append(member)

    for group in (exact, first, prefix):
        if group:
            return group

    return []


# =========================================================
# ACTION REQUEST VALIDATION
# =========================================================

def action_is_explicit(user_text, action):
    """
    Check that the user's original message explicitly requested
    the action. Supports common English and Hindi/Punjabi words.
    """

    if action == "dm":
        patterns = (
            r"\bdm\b",
            r"\bdms\b",
            r"\bdirect\s+message\b",
            r"\bmessage\b",
            r"\bmsg\b",
            r"\btext\b",
            r"\b bhej(?:o|na)?\b",
            r"\b bhej(?:o|na)?\b",
            r"\bkar(?:o)?\b",
        )
    else:
        patterns = (
            r"\bping\b",
            r"\bmention\b",
            r"\btag\b",
            r"\bnotify\b",
            r"\bcall\s+out\b",
            r"\b bula(?:o|na)?\b",
        )

    return any(
        re.search(pattern, user_text, re.IGNORECASE)
        for pattern in patterns
    )


# =========================================================
# NATURAL CHAT DM / PING ACTIONS
# =========================================================

async def run_action(message, action, name, text):
    no_mentions = discord.AllowedMentions.none()

    async def say(content):
        await message.reply(
            content,
            mention_author=False,
            allowed_mentions=no_mentions
        )

    if not message.guild:
        await say("I can only do that inside a server. 🦋")
        return

    action = action.lower()

    if action not in ("dm", "ping"):
        await say("I don't recognize that action. 🦋")
        return

    if not action_is_explicit(message.content, action):
        logger.warning(
            "Blocked non-explicit action | user=%s action=%s",
            message.author.id,
            action
        )
        await say("I need an explicit request before doing that. 🦋")
        return

    name = name.strip().strip("@").strip()

    if not name or name.lower() in ("everyone", "here"):
        await say("Please tell me exactly which member. 🦋")
        return

    mention_match = re.fullmatch(r"<@!?(\d+)>", name)

    if mention_match:
        member = message.guild.get_member(int(mention_match.group(1)))
        matches = [member] if member else []
    else:
        matches = find_members(message.guild, name)

    if not matches:
        await say(
            "I couldn't find "
            f"**{discord.utils.escape_mentions(name)}** "
            "in this server. 🦋"
        )
        return

    if len(matches) > 1:
        await say(
            "I found more than one member with that name. "
            "Please mention them directly. 🦋"
        )
        return

    target = matches[0]

    if target.bot:
        await say("I can't send this action to another bot. 🦋")
        return

    text = re.sub(r"<@!?\d+>", "", text).strip()

    if not text:
        await say("Please include a message. 🩵")
        return

    timestamps = dm_timestamps if action == "dm" else mention_timestamps
    key = (message.author.id, target.id, action)
    now = asyncio.get_running_loop().time()

    if now - timestamps[key] < DM_COOLDOWN:
        await say("Wait a little before sending another request. 🦋")
        return

    timestamps[key] = now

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
            f"({message.author.display_name} says) {text}"
        )

    await say(("🩵 " if success else "⚠️ ") + result)


# =========================================================
# MESSAGE DETECTION
# =========================================================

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

    # Eris replies to people who DM her.
    if isinstance(message.channel, discord.DMChannel):
        return True

    if bot.user is None:
        return False

    # Reply when mentioned.
    if bot.user in message.mentions:
        return True

    # Do not interrupt conversations between other members.
    if message.mentions:
        return False

    # Reply to direct replies to Eris.
    return await is_reply_to_eris(message)


# =========================================================
# CLEAN MESSAGE
# =========================================================

def clean_message(message):
    content = message.content

    if bot.user:
        content = re.sub(
            rf"<@!?{bot.user.id}>",
            ERIS_NAME,
            content
        )

    return content.strip()


# =========================================================
# GEMINI ERROR CLASSIFICATION
# =========================================================

def get_api_error_code(error):
    code = getattr(error, "code", None)

    if isinstance(code, int):
        return code

    response = getattr(error, "response", None)
    status = getattr(response, "status_code", None)

    if isinstance(status, int):
        return status

    return None


def is_temporary_gemini_error(error):
    code = get_api_error_code(error)

    if code in (408, 429, 500, 502, 503, 504):
        return True

    if isinstance(
        error,
        (asyncio.TimeoutError, TimeoutError, ConnectionError, OSError)
    ):
        return True

    name = type(error).__name__.lower()

    temporary_names = (
        "timeout",
        "connection",
        "temporarilyunavailable",
        "serviceunavailable"
    )

    return any(item in name for item in temporary_names)


def get_retry_delay(attempt):
    index = min(attempt - 1, len(RETRY_DELAYS) - 1)
    return RETRY_DELAYS[index] + random.uniform(0, 1)


def get_models():
    models = [
        MODEL_NAME.strip(),
        FALLBACK_MODEL.strip()
    ]

    if EXTRA_MODELS:
        models.extend(
            item.strip()
            for item in EXTRA_MODELS.split(",")
            if item.strip()
        )

    return list(dict.fromkeys(model for model in models if model))


# =========================================================
# ONE GEMINI MODEL WITH RETRIES
# =========================================================

async def request_gemini_model(model, contents, config, user_id):
    for attempt in range(1, MAX_RETRIES_PER_MODEL + 1):
        try:
            logger.info(
                "Gemini request | model=%s attempt=%s/%s user=%s",
                model,
                attempt,
                MAX_RETRIES_PER_MODEL,
                user_id
            )

            response = await asyncio.wait_for(
                gemini.aio.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config
                ),
                timeout=GEMINI_REQUEST_TIMEOUT
            )

            answer = response.text

            if not answer or not answer.strip():
                logger.warning(
                    "Gemini returned an empty response | model=%s",
                    model
                )
                return None

            logger.info("Gemini success | model=%s", model)
            return answer.strip()

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            code = get_api_error_code(exc)

            # Authentication and request errors will not be fixed
            # by retrying another model.
            if code in (400, 401, 403):
                logger.error(
                    "Non-retryable Gemini API error | code=%s model=%s: %s",
                    code,
                    model,
                    exc
                )
                raise

            # A model-specific 404 should allow the next model to run.
            if code == 404:
                logger.warning(
                    "Gemini model not found or unavailable | model=%s: %s",
                    model,
                    exc
                )
                return None

            if not is_temporary_gemini_error(exc):
                logger.warning(
                    "Gemini model request failed | model=%s: %s",
                    model,
                    exc,
                    exc_info=True
                )
                return None

            logger.warning(
                "%s temporarily unavailable: %s",
                model,
                exc
            )

            if attempt < MAX_RETRIES_PER_MODEL:
                delay = get_retry_delay(attempt)

                logger.warning(
                    "Retrying %s in %.1f seconds",
                    model,
                    delay
                )

                await asyncio.sleep(delay)

    logger.warning("Model exhausted retries: %s", model)
    return None


# =========================================================
# GEMINI RESPONSE GENERATOR
# =========================================================

async def generate_eris_response(message):
    user_id = str(message.author.id)
    user_text = clean_message(message)

    if not user_text:
        user_text = "Hello, Eris!"

    async with conversation_locks[user_id]:
        history = await asyncio.to_thread(
            load_user_memory,
            user_id,
            user_text
        )

        contents = []

        for role, history_text in history:
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part(text=history_text)]
                )
            )

        server_name = (
            message.guild.name if message.guild else "Private DM"
        )

        channel_name = getattr(
            message.channel,
            "name",
            "Private DM"
        )

        context_text = (
            f"[Discord server: {server_name}]\n"
            f"[Channel: {channel_name}]\n"
            f"[Member: {message.author.display_name}]\n\n"
            f"{user_text}"
        )

        contents.append(
            types.Content(
                role="user",
                parts=[types.Part(text=context_text)]
            )
        )

        config = types.GenerateContentConfig(
            system_instruction=get_eris_personality(),
            max_output_tokens=MAX_OUTPUT_TOKENS,
            thinking_config=types.ThinkingConfig(
                thinking_level="LOW"
            )
        )

        models = get_models()

        logger.info("Configured Gemini models: %s", models)

        async def try_models():
            for index, model in enumerate(models):
                if index > 0:
                    logger.warning(
                        "Switching to backup Gemini model: %s",
                        model
                    )

                answer = await request_gemini_model(
                    model,
                    contents,
                    config,
                    user_id
                )

                if answer:
                    return answer

            return None

        try:
            answer = await asyncio.wait_for(
                try_models(),
                timeout=MAX_GENERATION_TIME
            )
        except asyncio.TimeoutError:
            logger.error("Gemini generation deadline exceeded.")
            raise RuntimeError(
                "Gemini generation took too long."
            )

        if not answer:
            logger.error("All configured Gemini models failed.")
            raise RuntimeError(
                "All configured Gemini models are unavailable."
            )

        # Store the visible conversation, not hidden action tags.
        memory_answer = ACTION_RE.sub("", answer).strip()

        try:
            await asyncio.to_thread(
                save_user_exchange,
                user_id,
                user_text,
                memory_answer or "Okay! 🦋"
            )
        except Exception:
            # A database problem should not discard a valid answer.
            logger.exception("Could not save conversation memory.")

        return answer


# =========================================================
# SEND ERIS RESPONSE
# =========================================================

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


# =========================================================
# BOT READY
# =========================================================

@bot.event
async def on_ready():
    logger.info("=" * 48)
    logger.info("ERIS ONLINE: %s", bot.user)
    logger.info("Bot ID: %s", bot.user.id)
    logger.info("Eris age: %s days", get_eris_age())
    logger.info("Primary model: %s", MODEL_NAME)
    logger.info("Backup model: %s", FALLBACK_MODEL)
    logger.info("Extra models: %s", EXTRA_MODELS or "None")
    logger.info("Servers: %s", len(bot.guilds))
    logger.info("Permanent memory: ENABLED")
    logger.info("Cross-server memory: ENABLED")
    logger.info("Private DM chatting: ENABLED")
    logger.info("DM delivery: ENABLED (no Eris opt-in)")
    logger.info("Plain DM formatting: ENABLED")
    logger.info("Member pings: ENABLED")
    logger.info("Automatic model fallback: ENABLED")
    logger.info("Smart retries: ENABLED")
    logger.info("=" * 48)


# =========================================================
# MAIN MESSAGE EVENT
# =========================================================

@bot.event
async def on_message(message):
    if message.author.bot:
        return

    # Commands must be processed before normal chat.
    await bot.process_commands(message)

    # Explicit direct format: @Eris dm @member: message
    if await handle_natural_request(message):
        return

    if not await should_eris_reply(message):
        return

    try:
        async with message.channel.typing():
            response = await generate_eris_response(message)

        actions = ACTION_RE.findall(response)
        visible = ACTION_RE.sub("", response).strip()

        if visible:
            await send_eris_message(message, visible)
        elif actions:
            await send_eris_message(message, "On it! 🦋")

        # Never execute more than one action from one AI response.
        if actions:
            action, name, action_text = actions[0]

            try:
                await run_action(
                    message,
                    action,
                    name,
                    action_text
                )
            except Exception:
                logger.exception("Natural action failed.")
                await message.reply(
                    "⚠️ I couldn't finish that request. 🦋",
                    mention_author=False,
                    allowed_mentions=discord.AllowedMentions.none()
                )

    except asyncio.CancelledError:
        raise

    except Exception:
        logger.exception("Error while responding to message.")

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
            logger.exception("Could not send error message.")


# =========================================================
# ERIS COMMAND
# =========================================================

@bot.command(name="eris")
async def eris_command(ctx):
    await ctx.reply(
        "୨୧ 𝑯𝒆𝒍𝒍𝒐! 𝑰'𝒎 𝑬𝒓𝒊𝒔! 🦋\n\n"
        "I'm Eris Arcane, your little magical companion! 🩵\n\n"
        "**My commands:**\n"
        "`!eris` - Meet me\n"
        "`!age` - Check my age\n"
        "`!memory` - Check saved memories\n"
        "`!reset` - Reset your conversation history\n"
        "`!dm @member message` - Send a DM\n"
        "`!mention @member message` - Ping a member\n\n"
        "You can also ask naturally, like: "
        "`@Eris dm @member: Come to VC!` 🦋\n\n"
        "You can also open my private inbox and chat with me! ✨",
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none()
    )


# =========================================================
# AGE COMMAND
# =========================================================

@bot.command(name="age")
async def age_command(ctx):
    await ctx.reply(
        f"🦋 I'm **{get_eris_age()} days old!** 🩵\n"
        "I'm still a little magical baby! ✨",
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none()
    )


# =========================================================
# MEMORY COMMAND
# =========================================================

@bot.command(name="memory")
async def memory_command(ctx):
    user_id = str(ctx.author.id)

    async with conversation_locks[user_id]:
        total = await asyncio.to_thread(
            count_user_memory,
            user_id
        )

    if total == 0:
        response = (
            "🦋 I don't have any saved conversations "
            "with you yet.\nLet's start our adventure! 🩵"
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
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none()
    )


# =========================================================
# RESET COMMAND
# =========================================================

@bot.command(name="reset")
async def reset_command(ctx):
    user_id = str(ctx.author.id)

    async with conversation_locks[user_id]:
        await asyncio.to_thread(
            delete_user_memory,
            user_id
        )

    await ctx.reply(
        "**Your conversation memory has been reset!** 🩵\n\n"
        "I've cleared your saved conversations "
        "across all channels and servers.",
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none()
    )


# =========================================================
# DM COMMAND — NO !dmoptin REQUIRED
# =========================================================

@bot.command(name="dm")
@commands.guild_only()
@commands.cooldown(3, 60, commands.BucketType.user)
async def dm_command(ctx, member: discord.Member, *, text: str):
    success, result = await send_member_dm(
        ctx.author,
        member,
        text,
        ctx.guild.id
    )

    await ctx.reply(
        ("🩵 " if success else "⚠️ ") + result,
        mention_author=False,
        allowed_mentions=discord.AllowedMentions.none()
    )


# =========================================================
# MEMBER PING COMMAND
# =========================================================

@bot.command(name="mention")
@commands.guild_only()
@commands.cooldown(5, 60, commands.BucketType.user)
async def mention_command(ctx, member: discord.Member, *, text: str):
    success, result = await mention_member(
        ctx.message,
        member,
        text
    )

    await ctx.send(
        ("🩵 " if success else "⚠️ ") + result,
        allowed_mentions=discord.AllowedMentions.none()
    )


# =========================================================
# COMMAND ERROR HANDLER
# =========================================================

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.CommandOnCooldown):
        await ctx.reply(
            f"Please wait {error.retry_after:.1f} seconds. 🦋",
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none()
        )
        return

    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.reply(
            "You're missing some information! 🩵\n"
            "Please check the command format.",
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none()
        )
        return

    if isinstance(error, commands.MemberNotFound):
        await ctx.reply(
            "I couldn't find that member in this server. 🦋",
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none()
        )
        return

    if isinstance(error, commands.NoPrivateMessage):
        await ctx.reply(
            "This command can only be used inside a server. 🩵",
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none()
        )
        return

    logger.error(
        "Command error: %s",
        error,
        exc_info=(type(error), error, error.__traceback__)
    )

    try:
        await ctx.reply(
            "Oops! Something went wrong. 🦋",
            mention_author=False,
            allowed_mentions=discord.AllowedMentions.none()
        )
    except discord.HTTPException:
        logger.exception("Could not send command error.")


# =========================================================
# STARTUP
# =========================================================

async def main():
    logger.info("Starting Eris...")

    initialize_database()

    logger.info("Permanent memory initialized.")
    logger.info("Connecting to Discord...")

    try:
        async with bot:
            await bot.start(DISCORD_TOKEN)
    finally:
        try:
            await gemini.aio.aclose()
        except Exception:
            logger.exception("Error closing Gemini client.")


# =========================================================
# RUN ERIS
# =========================================================

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Eris has been stopped.")
    except Exception:
        logger.exception("Fatal startup error.")
