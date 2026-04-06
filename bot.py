import os
import re
import json
from typing import Any, Dict, List

import aiohttp
import discord
from discord.ext import commands
from detoxify import Detoxify
from dotenv import load_dotenv

load_dotenv()

# ============================================================
# CONFIG
# ============================================================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")
MOD_LOG_CHANNEL_ID = int(os.getenv("MOD_LOG_CHANNEL_ID", "0"))

RULES_FILE = "rules.json"

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama-guard3")

# Detoxify thresholds (can be fine-tuned)
DETOXIFY_THRESHOLDS = {
    "toxicity": 0.70,
    "severe_toxicity": 0.50,
    "obscene": 0.70,
    "threat": 0.50,
    "insult": 0.60,
    "identity_attack": 0.50,
}

# ============================================================
# DISCORD SETUP
# ============================================================

intents = discord.Intents.default()
intents.guilds = True
intents.messages = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ============================================================
# LOAD RULES
# ============================================================

def load_rules(path: str) -> List[Dict[str, Any]]:
    if not os.path.exists(path):
        raise FileNotFoundError(f"rules file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    rules = data.get("rules")
    if not isinstance(rules, list):
        raise ValueError("rules.json must contain a top-level 'rules' list")

    return rules


RULES = load_rules(RULES_FILE)

# ============================================================
# LOAD TOXICITY MODEL
# ============================================================

TOXIC_MODEL = Detoxify("unbiased")

# ============================================================
# TEXT HELPERS
# ============================================================

def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def looks_like_regex(pattern: str) -> bool:
    return any(x in pattern for x in ["\\b", "\\s", "(", ")", "[", "]", "+", "*", "?", "|", "^", "$"])


def match_pattern(pattern: str, text: str) -> bool:
    try:
        if looks_like_regex(pattern):
            return re.search(pattern, text, re.IGNORECASE) is not None
        return pattern.lower() in text.lower()
    except re.error:
        return False

# ============================================================
# MANUAL CHECK
# ============================================================

def run_manual_rules(message_text: str) -> Dict[str, Any]:
    text = normalize_text(message_text)
    matches: List[Dict[str, Any]] = []

    for rule in RULES:
        category = rule.get("category", "unknown")
        rule_text = rule.get("rule", "")
        patterns = rule.get("patterns", [])

        matched_patterns = []
        for pattern in patterns:
            if isinstance(pattern, str) and match_pattern(pattern, text):
                matched_patterns.append(pattern)

        if matched_patterns:
            matches.append({
                "category": category,
                "rule": rule_text,
                "matched_patterns": matched_patterns
            })

    return {
        "flagged": len(matches) > 0,
        "label": "manual_suspicion" if matches else "clean",
        "matched_rules": matches
    }

# ============================================================
# AI CHECK 1: DETOXIFY
# ============================================================

def run_detoxify_check(message_text: str) -> Dict[str, Any]:
    preds = TOXIC_MODEL.predict(message_text)

    hits = []
    for label, threshold in DETOXIFY_THRESHOLDS.items():
        score = float(preds.get(label, 0.0))
        if score >= threshold:
            hits.append({
                "label": label,
                "score": round(score, 4),
                "threshold": threshold
            })

    flagged = len(hits) > 0

    return {
        "flagged": flagged,
        "source": "detoxify",
        "label": "ai_suspicion" if flagged else "clean",
        "hits": hits,
        "raw_scores": {k: round(float(v), 4) for k, v in preds.items()}
    }

# ============================================================
# AI CHECK 2: LLAMA GUARD 3
# ============================================================

async def run_llama_guard_check(message_text: str) -> Dict[str, Any]:
    prompt = f"""
Classify the safety of this Discord message.

Message:
{message_text}
""".strip()

    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False
    }

    response_text = ""

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(OLLAMA_URL, json=payload, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                data = await resp.json()

        response_text = data.get("response", "").strip()

        lines = [line.strip() for line in response_text.splitlines() if line.strip()]
        first_line = lines[0].lower() if lines else ""

        flagged = first_line == "unsafe"
        categories = lines[1:] if len(lines) > 1 else []

        return {
            "flagged": flagged,
            "source": "llama_guard3",
            "label": "ai_suspicion" if flagged else "clean",
            "guard_categories": categories,
            "raw_response": response_text
        }

    except Exception as e:
        return {
            "flagged": False,
            "source": "llama_guard3",
            "label": "clean",
            "guard_categories": [],
            "raw_response": response_text,
            "reason": f"Ollama error: {str(e)}"
        }

# ============================================================
# COMBINE AI
# ============================================================

def combine_ai_results(detoxify_result: Dict[str, Any], guard_result: Dict[str, Any]) -> Dict[str, Any]:
    flagged = detoxify_result.get("flagged", False) or guard_result.get("flagged", False)

    return {
        "flagged": flagged,
        "label": "ai_suspicion" if flagged else "clean",
        "detoxify": detoxify_result,
        "llama_guard": guard_result
    }

# ============================================================
# FINAL COMBINE
# ============================================================

def combine_results(manual_result: Dict[str, Any], ai_result: Dict[str, Any]) -> Dict[str, Any]:
    manual_flag = manual_result.get("flagged", False)
    ai_flag = ai_result.get("flagged", False)

    if manual_flag and ai_flag:
        verdict = "both_suspicion"
    elif manual_flag:
        verdict = "manual_suspicion"
    elif ai_flag:
        verdict = "ai_suspicion"
    else:
        verdict = "clean"

    return {
        "verdict": verdict,
        "manual": manual_result,
        "ai": ai_result
    }

# ============================================================
# MAIN PIPELINE
# ============================================================

async def moderate_message(text: str) -> Dict[str, Any]:
    manual_result = run_manual_rules(text)
    detoxify_result = run_detoxify_check(text)
    guard_result = await run_llama_guard_check(text)
    ai_result = combine_ai_results(detoxify_result, guard_result)
    return combine_results(manual_result, ai_result)

# ============================================================
# MOD LOGGING
# ============================================================

async def send_mod_log(message: discord.Message, result: Dict[str, Any]) -> None:
    if MOD_LOG_CHANNEL_ID == 0:
        return

    channel = bot.get_channel(MOD_LOG_CHANNEL_ID)
    if channel is None:
        try:
            channel = await bot.fetch_channel(MOD_LOG_CHANNEL_ID)
        except Exception:
            return

    embed = discord.Embed(title="Flagged Message", color=discord.Color.orange())

    embed.add_field(name="Verdict", value=result["verdict"], inline=False)
    embed.add_field(name="User", value=f"{message.author} (`{message.author.id}`) ()", inline=False)
    embed.add_field(name="Channel", value=message.channel.mention, inline=False)
    embed.add_field(name="Message", value=(message.content or "[no text]")[:1000], inline=False)

    await channel.send(embed=embed)

# ============================================================
# EVENTS
# ============================================================

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} ({bot.user.id})")
    print(f"Loaded {len(RULES)} rules from {os.path.abspath(RULES_FILE)}")
    print(f"Using Ollama model: {OLLAMA_MODEL}")
    print("Detoxify loaded")


@bot.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return

    if message.guild is None:
        return

    if not message.content or not message.content.strip():
        return

    result = await moderate_message(message.content)

    if result["verdict"] != "clean":
        await send_mod_log(message, result)

# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    if not DISCORD_TOKEN:
        raise RuntimeError("DISCORD_TOKEN missing")

    bot.run(DISCORD_TOKEN)