"""
RS TEAM Admin + AI Telegram Bot
Python 3.10+
Install: pip install -r requirements.txt
Run:     python rs_team_bot.py

Environment variables:
  BOT_TOKEN       Telegram bot token from @BotFather
  OPENAI_API_KEY  OpenAI API key (needed for AI replies)
  OWNER_ID        Your numeric Telegram user ID (recommended)
  OWNER_USERNAME  Default: Rsteam098123
  AI_MODEL        Default: gpt-4.1-mini

Notes:
- Add the bot as an administrator in groups/channels for moderation features.
- BotFather commands are registered automatically on startup.
- The command menu is separate from the text footer; every bot reply includes the RS TEAM Boss footer.
"""

import os
import logging
from collections import defaultdict

from openai import OpenAI
from telegram import Update, BotCommand, ChatPermissions
from telegram.constants import ChatType
from telegram.ext import (
    Application, CommandHandler, MessageHandler, ContextTypes, filters
)
from telegram.error import TelegramError

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("rs-team-bot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "0") or 0)
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "Rsteam098123").lstrip("@")
AI_MODEL = os.getenv("AI_MODEL", "gpt-4.1-mini")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN সেট করা নেই। Environment variable BOT_TOKEN দিন।")

ai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

FOOTER = "\n\n👑 RS TEAM BOSS"
BOT_CREDIT = (
    "আমাকে তৈরি করেছে আর পরিচালনা করছে RS TEAM — "
    "বাংলাদেশ হ্যাকার কমিউনিটির অ্যাডমিন শাওন বস।\n"
    f"Owner: @{OWNER_USERNAME}"
)

COMMANDS = [
    ("start", "🚀 Start RS TEAM Bot"),
    ("help", "📚 Show All Help Commands"),
    ("group", "👥 Group Information"),
    ("channel", "📢 Channel Information"),
    ("owner", "👑 Contact Bot Owner"),
    ("admins", "🛡️ Show Group Admins"),
    ("id", "🆔 Get Your ID"),
    ("info", "ℹ️ User Information"),
    ("ping", "⚡ Check Bot Speed"),
    ("rules", "📜 Group Rules"),
    ("report", "🚨 Report a Problem"),
    ("ban", "🔨 Ban a User"),
    ("unban", "🔓 Unban a User"),
    ("kick", "👢 Kick a User"),
    ("mute", "🔇 Mute a User"),
    ("unmute", "🔊 Unmute a User"),
    ("warn", "⚠️ Warn a User"),
    ("unwarn", "✅ Remove User Warning"),
    ("warnings", "📋 Check User Warnings"),
    ("promote", "⬆️ Promote Admin"),
    ("demote", "⬇️ Demote Admin"),
    ("pin", "📌 Pin a Message"),
    ("unpin", "📍 Unpin a Message"),
    ("lock", "🔒 Lock Group"),
    ("unlock", "🔓 Unlock Group"),
    ("setwelcome", "👋 Set Welcome Message"),
    ("delwelcome", "❌ Delete Welcome Message"),
    ("setrules", "📝 Set Group Rules"),
    ("broadcast", "📢 Send Broadcast"),
    ("stats", "📊 Bot Statistics"),
]

HELP_TEXT = """🤖 RS TEAM ADMIN BOT — COMMANDS

/start - 🚀 Start RS TEAM Bot
/help - 📚 Show All Help Commands
/group - 👥 Group Information
/channel - 📢 Channel Information
/owner - 👑 Contact Bot Owner
/admins - 🛡️ Show Group Admins
/id - 🆔 Get Your ID
/info - ℹ️ User Information
/ping - ⚡ Check Bot Speed
/rules - 📜 Group Rules
/report - 🚨 Report a Problem
/ban - 🔨 Ban a User (reply)
/unban - 🔓 Unban a User (user ID)
/kick - 👢 Kick a User (reply)
/mute - 🔇 Mute a User (reply)
/unmute - 🔊 Unmute a User (reply)
/warn - ⚠️ Warn a User (reply)
/unwarn - ✅ Remove User Warning (reply)
/warnings - 📋 Check User Warnings (reply)
/promote - ⬆️ Promote Admin (reply)
/demote - ⬇️ Demote Admin (reply)
/pin - 📌 Pin a Message (reply)
/unpin - 📍 Unpin a Message
/lock - 🔒 Lock Group
/unlock - 🔓 Unlock Group
/setwelcome TEXT - 👋 Set Welcome Message
/delwelcome - ❌ Delete Welcome Message
/setrules TEXT - 📝 Set Group Rules
/broadcast TEXT - 📢 Owner only
/stats - 📊 Bot Statistics

AI: যেকোনো সাধারণ প্রশ্ন লিখুন—বট প্রশ্নের ভাষা ও মুড অনুযায়ী উত্তর দেওয়ার চেষ্টা করবে।
Moderation commands ব্যবহার করতে বটকে গ্রুপে Admin permission দিন."""

# Simple runtime storage. For production, replace with a database.
warnings = defaultdict(int)
welcome_text = {}
rules_text = {}
known_chats = set()
message_count = 0


def with_footer(text: str) -> str:
    return (text or "") + FOOTER


async def reply(update: Update, text: str):
    if update.effective_message:
        await update.effective_message.reply_text(with_footer(text))


def is_owner(update: Update) -> bool:
    user = update.effective_user
    return bool(user and OWNER_ID and user.id == OWNER_ID)


async def require_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    chat = update.effective_chat
    user = update.effective_user
    if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await reply(update, "এই কমান্ডটি শুধু গ্রুপে ব্যবহার করা যাবে।")
        return False
    try:
        member = await context.bot.get_chat_member(chat.id, user.id)
        if member.status not in ("administrator", "creator") and not is_owner(update):
            await reply(update, "দুঃখিত, এই কমান্ডটি শুধু গ্রুপ Admin ব্যবহার করতে পারবেন।")
            return False
    except TelegramError:
        await reply(update, "Admin permission যাচাই করা যাচ্ছে না।")
        return False
    return True


def target_from_reply(update: Update):
    msg = update.effective_message
    return msg.reply_to_message.from_user if msg and msg.reply_to_message else None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(
        update,
        "👋 স্বাগতম! আমি RS TEAM Admin & AI Bot.\n"
        "গ্রুপ ম্যানেজমেন্টের জন্য /help লিখুন। যেকোনো প্রশ্ন সরাসরি লিখতে পারেন।\n\n"
        + BOT_CREDIT,
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, HELP_TEXT)


async def owner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, f"👑 Bot Owner: @{OWNER_USERNAME}\n{BOT_CREDIT}")


async def get_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    await reply(update, f"🆔 Your ID: {user.id}\nChat ID: {chat.id}")


async def info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await reply(
        update,
        f"ℹ️ Name: {user.full_name}\nUsername: "
        f"@{user.username if user.username else ' নেই'}\nUser ID: {user.id}",
    )


async def group_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    await reply(update, f"👥 Group: {chat.title or 'N/A'}\nChat ID: {chat.id}\nType: {chat.type}")


async def channel_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    await reply(update, f"📢 Chat/Channel: {chat.title or 'N/A'}\nID: {chat.id}\nType: {chat.type}")


async def admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        return await reply(update, "এই কমান্ডটি গ্রুপে ব্যবহার করুন।")
    try:
        members = await context.bot.get_chat_administrators(chat.id)
        lines = [f"• {m.user.full_name} (@{m.user.username})" if m.user.username else f"• {m.user.full_name}"
                 for m in members]
        await reply(update, "🛡️ Group Admins:\n" + "\n".join(lines))
    except TelegramError as e:
        await reply(update, f"Admin list পাওয়া যায়নি: {e}")


async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, "🏓 Pong! RS TEAM Bot is online.")


async def rules(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await reply(update, rules_text.get(chat_id, "এই গ্রুপের Rules এখনো সেট করা হয়নি।"))


async def setrules(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_admin(update, context):
        return
    value = " ".join(context.args).strip()
    if not value:
        return await reply(update, "ব্যবহার: /setrules আপনার গ্রুপের নিয়ম")
    rules_text[update.effective_chat.id] = value
    await reply(update, "✅ Group rules সেট করা হয়েছে।")


async def report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    detail = " ".join(context.args).strip() or "কোনো বিবরণ দেওয়া হয়নি"
    await reply(update, f"🚨 Report গ্রহণ করা হয়েছে।\nবিবরণ: {detail}\nপ্রয়োজনে Owner-এর সাথে যোগাযোগ করুন: @{OWNER_USERNAME}")


async def setwelcome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_admin(update, context):
        return
    value = " ".join(context.args).strip()
    if not value:
        return await reply(update, "ব্যবহার: /setwelcome স্বাগতম {name}")
    welcome_text[update.effective_chat.id] = value
    await reply(update, "✅ Welcome message সেট করা হয়েছে। {name} লিখলে সদস্যের নাম বসবে।")


async def delwelcome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await require_admin(update, context):
        return
    welcome_text.pop(update.effective_chat.id, None)
    await reply(update, "✅ Welcome message মুছে দেওয়া হয়েছে।")


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, f"📊 Runtime message count: {message_count}\nKnown chats: {len(known_chats)}")


async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_owner(update):
        return await reply(update, "এই কমান্ড শুধু নির্ধারিত Owner ব্যবহার করতে পারবেন।")
    text = " ".join(context.args).strip()
    if not text:
        return await reply(update, "ব্যবহার: /broadcast আপনার বার্তা")
    sent, failed = 0, 0
    for chat_id in list(known_chats):
        try:
            await context.bot.send_message(chat_id, with_footer(text))
            sent += 1
        except TelegramError:
            failed += 1
    await reply(update, f"📢 Broadcast শেষ। Sent: {sent}, Failed: {failed}")


async def moderation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    command = update.effective_message.text.split()[0].split("@")[0][1:]
    if not await require_admin(update, context):
        return
    chat = update.effective_chat
    target = target_from_reply(update)

    if command == "unban":
        if not context.args:
            return await reply(update, "ব্যবহার: /unban USER_ID")
        try:
            await context.bot.unban_chat_member(chat.id, int(context.args[0]))
            return await reply(update, "🔓 User unban করা হয়েছে।")
        except (ValueError, TelegramError) as e:
            return await reply(update, f"Unban করা যায়নি: {e}")

    if command in ("unpin",):
        try:
            await context.bot.unpin_all_chat_messages(chat.id)
            return await reply(update, "📍 সব pinned message unpin করা হয়েছে।")
        except TelegramError as e:
            return await reply(update, f"Unpin করা যায়নি: {e}")

    if command in ("lock", "unlock"):
        try:
            if command == "lock":
                perms = ChatPermissions(can_send_messages=False)
                await context.bot.set_chat_permissions(chat.id, perms)
                return await reply(update, "🔒 Group chat lock করা হয়েছে।")
            perms = ChatPermissions(
                can_send_messages=True, can_send_audios=True, can_send_documents=True,
                can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
                can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
                can_add_web_page_previews=True
            )
            await context.bot.set_chat_permissions(chat.id, perms)
            return await reply(update, "🔓 Group chat unlock করা হয়েছে।")
        except TelegramError as e:
            return await reply(update, f"Lock/Unlock করা যায়নি: {e}")

    if not target:
        return await reply(update, f"/{command} ব্যবহার করতে যে সদস্যের ওপর কাজ করবেন তার মেসেজে Reply দিন।")

    try:
        if command == "ban":
            await context.bot.ban_chat_member(chat.id, target.id)
            result = "🔨 User ban করা হয়েছে।"
        elif command == "kick":
            await context.bot.ban_chat_member(chat.id, target.id)
            await context.bot.unban_chat_member(chat.id, target.id)
            result = "👢 User group থেকে kick করা হয়েছে।"
        elif command == "mute":
            await context.bot.restrict_chat_member(
                chat.id, target.id, ChatPermissions(can_send_messages=False)
            )
            result = "🔇 User mute করা হয়েছে।"
        elif command == "unmute":
            await context.bot.restrict_chat_member(
                chat.id, target.id,
                ChatPermissions(can_send_messages=True, can_send_audios=True,
                    can_send_documents=True, can_send_photos=True, can_send_videos=True,
                    can_send_video_notes=True, can_send_voice_notes=True,
                    can_send_polls=True, can_send_other_messages=True,
                    can_add_web_page_previews=True)
            )
            result = "🔊 User unmute করা হয়েছে।"
        elif command == "warn":
            warnings[(chat.id, target.id)] += 1
            result = f"⚠️ {target.full_name}-কে warning দেওয়া হয়েছে। মোট: {warnings[(chat.id, target.id)]}"
        elif command == "unwarn":
            warnings[(chat.id, target.id)] = max(0, warnings[(chat.id, target.id)] - 1)
            result = "✅ একটি warning সরানো হয়েছে।"
        elif command == "warnings":
            result = f"📋 {target.full_name}-এর warning: {warnings[(chat.id, target.id)]}"
        elif command == "promote":
            await context.bot.promote_chat_member(
                chat.id, target.id, can_manage_chat=True, can_delete_messages=True,
                can_restrict_members=True, can_invite_users=True, can_pin_messages=True
            )
            result = "⬆️ User-কে Admin permission দেওয়া হয়েছে।"
        elif command == "demote":
            await context.bot.promote_chat_member(
                chat.id, target.id, can_change_info=False, can_post_messages=False,
                can_edit_messages=False, can_delete_messages=False, can_invite_users=False,
                can_restrict_members=False, can_pin_messages=False, can_promote_members=False,
                can_manage_chat=False
            )
            result = "⬇️ Admin permission সরানো হয়েছে।"
        elif command == "pin":
            if not update.effective_message.reply_to_message:
                return await reply(update, "যে মেসেজ pin করবেন সেটিতে Reply দিন।")
            await context.bot.pin_chat_message(chat.id, update.effective_message.reply_to_message.message_id)
            result = "📌 Message pin করা হয়েছে।"
        else:
            return
        await reply(update, result)
    except TelegramError as e:
        await reply(update, f"কাজটি করা যায়নি। Bot-এর Admin permission পরীক্ষা করুন।\nকারণ: {e}")


async def ai_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global message_count
    msg = update.effective_message
    if not msg or not msg.text or msg.text.startswith("/"):
        return
    message_count += 1
    known_chats.add(update.effective_chat.id)

    if not ai_client:
        return await reply(update, "AI উত্তর চালু করতে সার্ভারে OPENAI_API_KEY সেট করতে হবে।")

    # Reply style: match language, seriousness, emotional tone, and desired detail.
    system_prompt = f"""
তুমি RS TEAM Admin Bot-এর সহানুভূতিশীল, বুদ্ধিমান AI সহকারী।
ব্যবহারকারীর ভাষায় উত্তর দেবে। প্রশ্ন মজার হলে স্বাভাবিকভাবে মজার, গুরুতর হলে
গম্ভীর ও নির্ভুল, মন খারাপ বা কষ্টের কথা হলে সহানুভূতিশীল ও শান্তভাবে উত্তর দেবে।
ব্যবহারকারীর আবেগকে উপহাস করবে না। অজানা তথ্য বানিয়ে বলবে না; নিশ্চিত না হলে তা
স্পষ্ট করবে। প্রশ্ন অস্পষ্ট হলে একটি ছোট পরিষ্কার প্রশ্ন করবে। সংক্ষিপ্ত প্রশ্নে
সংক্ষিপ্ত উত্তর, বিস্তারিত প্রশ্নে ধাপে ধাপে উত্তর দেবে। বিপজ্জনক বা বেআইনি কাজে
সহায়তা করবে না; নিরাপদ বিকল্প দেবে। চিকিৎসা/আইন/অর্থ বিষয়ে প্রয়োজন হলে বিশেষজ্ঞের
পরামর্শ নিতে বলবে। নিজের পরিচয় জানতে চাইলে বলবে তুমি RS TEAM-এর AI Bot।
কে তৈরি করেছে জানতে চাইলে বলবে: {BOT_CREDIT}
প্রতিটি উত্তরের শেষে ঠিক এই স্বাক্ষরটি দেবে: 👑 RS TEAM BOSS
"""
    try:
        response = ai_client.responses.create(
            model=AI_MODEL,
            instructions=system_prompt,
            input=msg.text,
            max_output_tokens=700,
        )
        answer = (response.output_text or "").strip()
        if not answer:
            answer = "দুঃখিত, এই মুহূর্তে উত্তর তৈরি করতে পারছি না। আবার চেষ্টা করুন।"
        # Ensure the requested signature is present exactly once.
        answer = answer.replace("👑 RS TEAM BOSS", "").strip()
        await msg.reply_text(answer + FOOTER)
    except Exception:
        log.exception("AI response failed")
        await reply(update, "দুঃখিত, এখন AI উত্তর দিতে সমস্যা হচ্ছে। একটু পরে আবার চেষ্টা করুন।")


async def welcome_new_members(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    known_chats.add(chat.id)
    template = welcome_text.get(chat.id, "👋 স্বাগতম {name}! RS TEAM-এ আপনাকে স্বাগতম।")
    for member in update.effective_message.new_chat_members:
        if member.id == context.bot.id:
            continue
        text = template.replace("{name}", member.full_name)
        await update.effective_message.reply_text(with_footer(text))


async def post_init(application: Application):
    await application.bot.set_my_commands([BotCommand(c, d) for c, d in COMMANDS])


def main():
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("owner", owner))
    app.add_handler(CommandHandler("id", get_id))
    app.add_handler(CommandHandler("info", info))
    app.add_handler(CommandHandler("group", group_info))
    app.add_handler(CommandHandler("channel", channel_info))
    app.add_handler(CommandHandler("admins", admins))
    app.add_handler(CommandHandler("ping", ping))
    app.add_handler(CommandHandler("rules", rules))
    app.add_handler(CommandHandler("setrules", setrules))
    app.add_handler(CommandHandler("report", report))
    app.add_handler(CommandHandler("setwelcome", setwelcome))
    app.add_handler(CommandHandler("delwelcome", delwelcome))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("broadcast", broadcast))

    for cmd in (
        "ban", "unban", "kick", "mute", "unmute", "warn", "unwarn",
        "warnings", "promote", "demote", "pin", "unpin", "lock", "unlock"
    ):
        app.add_handler(CommandHandler(cmd, moderation))

    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, welcome_new_members))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, ai_answer))

    log.info("RS TEAM Bot starting...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
