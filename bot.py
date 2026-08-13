"""
Telegram bot: users send an EVM address and get back its zkLTC balance
on the LitVM testnet (LiteForge, chain ID 4441).

Works in:
  - Private chat (DM the bot)
  - Groups (add the bot to a group; disable "Group Privacy" in @BotFather
    so it can read plain messages, or have people reply/mention it)
  - Inline mode, anywhere on Telegram (type "@your_bot_username 0xADDRESS"
    in any chat, group, or channel comment section) - this is the easiest
    way for people to use it without adding it as a member.

Requirements:
    pip install python-telegram-bot requests

Usage:
    export TELEGRAM_BOT_TOKEN="your_botfather_token"
    python bot.py
"""

import os
import re
import logging
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InlineQueryResultArticle, InputTextMessageContent
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, CommandHandler, InlineQueryHandler, filters

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("zkltc-bot")

# --- LitVM testnet network config ---
RPC_URL = "https://liteforge.rpc.caldera.xyz/http"  # official LitVM LiteForge RPC
CHAIN_ID = 4441
DECIMALS = 18

# --- Social ---
X_USERNAME = "eloyfel"
X_URL = f"https://x.com/{X_USERNAME}"
FOLLOW_BUTTON = InlineKeyboardMarkup(
    [[InlineKeyboardButton("🐦 Follow me on X", url=X_URL)]]
)

ADDRESS_RE = re.compile(r"0x[a-fA-F0-9]{40}")


def get_zkltc_balance(address: str) -> float:
    """Query the native (zkLTC) balance of an address via JSON-RPC."""
    payload = {
        "jsonrpc": "2.0",
        "method": "eth_getBalance",
        "params": [address, "latest"],
        "id": 1,
    }
    resp = requests.post(RPC_URL, json=payload, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise RuntimeError(data["error"].get("message", "RPC error"))
    wei = int(data["result"], 16)
    return wei / (10 ** DECIMALS)


WELCOME_IMAGE = "welcome.jpg"  # local file path, or an https:// URL


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    caption = (
        "Check your zkLTC balance\n\n"
        "Send your wallet address (starts with 0x)\n\n"
        "I'll tell you its zkLTC balance on the LitVM testnet. You can also "
        "use me inline in any chat: type @{} followed by an address.".format(
            context.bot.username
        )
    )
    try:
        with open(WELCOME_IMAGE, "rb") as photo:
            await update.message.reply_photo(
                photo=photo, caption=caption, reply_markup=FOLLOW_BUTTON
            )
    except FileNotFoundError:
        # Falls back to text-only if no image is set up yet
        await update.message.reply_text(caption, reply_markup=FOLLOW_BUTTON)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    match = ADDRESS_RE.fullmatch(text) or ADDRESS_RE.search(text)

    if not match:
        await update.message.reply_text(
            "I didn't spot a valid address. It should look like: 0x1234...abcd"
        )
        return

    address = match.group(0)
    await update.message.reply_chat_action("typing")

    try:
        balance = get_zkltc_balance(address)
    except Exception as e:
        log.error("Error fetching balance: %s", e)
        await update.message.reply_text(
            "Had trouble reaching the LitVM RPC. Try again in a moment."
        )
        return

    await update.message.reply_text(
        f"💧 {address}\nBalance: {balance:.6f} zkLTC (LitVM testnet)",
        reply_markup=FOLLOW_BUTTON,
    )


async def inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Lets anyone type '@your_bot 0xADDRESS' in any chat/group/channel comment."""
    query = update.inline_query.query.strip()
    match = ADDRESS_RE.search(query)

    if not match:
        return

    address = match.group(0)
    try:
        balance = get_zkltc_balance(address)
        result_text = f"💧 {address}\nBalance: {balance:.6f} zkLTC (LitVM testnet)"
        title = f"{balance:.6f} zkLTC"
    except Exception as e:
        log.error("Inline query error: %s", e)
        result_text = "Couldn't reach the LitVM RPC right now."
        title = "Error fetching balance"

    results = [
        InlineQueryResultArticle(
            id=address,
            title=title,
            description=address,
            input_message_content=InputTextMessageContent(result_text),
        )
    ]
    await update.inline_query.answer(results, cache_time=10)


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Missing TELEGRAM_BOT_TOKEN environment variable")

    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(InlineQueryHandler(inline_query))

    log.info("Bot running...")
    app.run_polling()


if __name__ == "__main__":
    main()
