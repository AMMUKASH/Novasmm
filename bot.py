import asyncio
import logging
import time
import uuid
from urllib.parse import urlparse

from telegram import ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatMemberStatus, ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    ContextTypes,
)

from config import (
    ADMIN_IDS,
    BOT_TOKEN,
    BOT_USERNAME,
    COOLDOWN_SECONDS,
    DEFAULT_QUANTITY,
    LOG_CHANNEL_ID,
    MAX_FREE_QUANTITY,
    OWNER_ID,
    OWNER_USERNAME,
    START_IMAGE_URL,
    SUPPORT_CHAT,
    UPDATE_CHANNEL,
    UPDATE_CHANNEL_USERNAME,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("NovaSmmPanalBot")

SMALL_CAPS_MAP: dict[str, str] = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ",
)


def sc(text: str) -> str:
    return text.translate(SMALL_CAPS_MAP)


def is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def is_admin(user_id: int | None) -> bool:
    return bool(user_id and user_id in ADMIN_IDS)


orders_db: dict[str, dict[str, str | int]] = {}
last_order_ts: dict[int, float] = {}
user_locks: dict[int, asyncio.Lock] = {}


async def send_log(context: ContextTypes.DEFAULT_TYPE, event_tag: str, body: str) -> None:
    if not LOG_CHANNEL_ID:
        return
    text = (
        f"<blockquote><b>⚡ {sc('nova smm log')} • #{event_tag}</b></blockquote>\n"
        f"{body}"
    )
    try:
        await context.bot.send_message(
            chat_id=LOG_CHANNEL_ID,
            text=text,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.warning("Log channel send failed: %s", exc)


async def is_user_subscribed(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    if is_admin(user_id):
        return True
    try:
        member = await context.bot.get_chat_member(
            chat_id=f"@{UPDATE_CHANNEL_USERNAME}",
            user_id=user_id,
        )
        return member.status in (
            ChatMemberStatus.MEMBER,
            ChatMemberStatus.ADMINISTRATOR,
            ChatMemberStatus.OWNER,
        )
    except TelegramError as exc:
        logger.warning("Force-sub check error for %s: %s", user_id, exc)
        return False


def build_fsb_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(f"📢 {sc('join update channel')}", url=UPDATE_CHANNEL)],
            [InlineKeyboardButton(f"✅ {sc('i have joined')}", callback_data="verify_fsb")],
        ]
    )


def build_start_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"📢 {sc('updates')}", url=UPDATE_CHANNEL),
                InlineKeyboardButton(f"💬 {sc('support')}", url=SUPPORT_CHAT),
            ],
            [
                InlineKeyboardButton(f"📚 {sc('help & guide')}", callback_data="open_help_guide"),
            ],
        ]
    )


def start_caption_text() -> str:
    return (
        f"<blockquote><b>🚀 {sc('nova smm panel bot')}</b></blockquote>\n\n"
        f"✨ <b>{sc('welcome to')} @{BOT_USERNAME}</b>\n"
        f"⚡ <b>{sc('free order queue & tracking system')}</b>\n\n"
        f"📌 <b>{sc('quick commands')}:</b>\n"
        f"• /order &lt;link&gt; [qty] — {sc('queue free order')}\n"
        f"• /status &lt;order_id&gt; — {sc('check order status')}\n"
        f"• /help — {sc('help menu')}\n"
        f"• /guide — {sc('complete guide')}\n\n"
        f"👑 <b>{sc('owner')}:</b> {OWNER_USERNAME}"
    )


def help_menu_text() -> str:
    return (
        f"<blockquote><b>📖 {sc('help menu')}</b></blockquote>\n\n"
        f"🔹 /start — {sc('start bot & banner')}\n"
        f"🔹 /help — {sc('show this help menu')}\n"
        f"🔹 /guide — {sc('read full usage guide')}\n"
        f"🔹 /order &lt;url&gt; [qty] — {sc('submit free order')}\n"
        f"🔹 /status &lt;id&gt; — {sc('track order progress')}\n"
        f"🔹 /complete &lt;id&gt; — {sc('admin mark completed')}\n\n"
        f"⚙️ <b>{sc('limits')}:</b> {sc('default')} <code>{DEFAULT_QUANTITY}</code> | "
        f"{sc('max')} <code>{MAX_FREE_QUANTITY}</code> | "
        f"{sc('cooldown')} <code>{COOLDOWN_SECONDS}s</code>"
    )


def full_guide_text() -> str:
    return (
        f"<blockquote><b>🧭 {sc('complete bot guide')}</b></blockquote>\n\n"
        f"<b>1️⃣ {sc('join channel')}:</b>\n"
        f"{sc('first join')} @{UPDATE_CHANNEL_USERNAME} {sc('to unlock commands')}.\n\n"
        f"<b>2️⃣ {sc('place order')}:</b>\n"
        f"{sc('send')} <code>/order https://example.com/post 100</code>. "
        f"{sc('quantity is optional and defaults to')} <code>{DEFAULT_QUANTITY}</code>.\n\n"
        f"<b>3️⃣ {sc('check status')}:</b>\n"
        f"{sc('send')} <code>/status NV-XXXXXXXX</code> {sc('to see pending or completed state')}.\n\n"
        f"<b>4️⃣ {sc('admin completion')}:</b>\n"
        f"{sc('admins use')} <code>/complete NV-XXXXXXXX</code> {sc('to complete order and notify user')}.\n\n"
        f"<b>5️⃣ {sc('support & updates')}:</b>\n"
        f"• {sc('updates')}: {UPDATE_CHANNEL}\n"
        f"• {sc('support')}: {SUPPORT_CHAT}\n"
        f"• {sc('owner')}: {OWNER_USERNAME}"
    )


async def ensure_fsb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    if not user:
        return False
    if await is_user_subscribed(context, user.id):
        return True
    msg = (
        f"<blockquote><b>🔒 {sc('channel join required')}</b></blockquote>\n\n"
        f"{sc('please join our update channel first to use')} @{BOT_USERNAME}."
    )
    if update.message:
        await update.message.reply_text(
            msg,
            parse_mode=ParseMode.HTML,
            reply_markup=build_fsb_keyboard(),
        )
    elif update.callback_query and update.callback_query.message:
        await update.callback_query.message.reply_text(
            msg,
            parse_mode=ParseMode.HTML,
            reply_markup=build_fsb_keyboard(),
        )
    return False


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    user = update.effective_user
    chat_type = update.effective_chat.type if update.effective_chat else "private"
    chat_title = update.effective_chat.title if update.effective_chat else "Private"

    await send_log(
        context,
        "START",
        f"• {sc('user')}: <code>{user.id}</code> (@{user.username or 'none'}) • {user.mention_html()}\n"
        f"• {sc('chat')}: <code>{chat_type}</code> ({chat_title})",
    )

    if not await ensure_fsb(update, context):
        return

    try:
        await update.message.reply_photo(
            photo=START_IMAGE_URL,
            caption=start_caption_text(),
            parse_mode=ParseMode.HTML,
            reply_markup=build_start_keyboard(),
        )
    except Exception as exc:
        logger.warning("Start photo send failed, falling back to text: %s", exc)
        await update.message.reply_text(
            start_caption_text(),
            parse_mode=ParseMode.HTML,
            reply_markup=build_start_keyboard(),
        )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    await send_log(
        context,
        "ALL_CMD",
        f"• {sc('command')}: <code>/help</code>\n"
        f"• {sc('user')}: <code>{update.effective_user.id}</code> (@{update.effective_user.username or 'none'})",
    )
    if not await ensure_fsb(update, context):
        return
    await update.message.reply_text(help_menu_text(), parse_mode=ParseMode.HTML)


async def guide_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    await send_log(
        context,
        "ALL_CMD",
        f"• {sc('command')}: <code>/guide</code>\n"
        f"• {sc('user')}: <code>{update.effective_user.id}</code> (@{update.effective_user.username or 'none'})",
    )
    if not await ensure_fsb(update, context):
        return
    await update.message.reply_text(
        full_guide_text(),
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def order_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    user = update.effective_user
    await send_log(
        context,
        "ALL_CMD",
        f"• {sc('command')}: <code>/order</code>\n"
        f"• {sc('user')}: <code>{user.id}</code> (@{user.username or 'none'})\n"
        f"• {sc('args')}: <code>{' '.join(context.args or []) or 'none'}</code>",
    )

    if not await ensure_fsb(update, context):
        return

    args = context.args or []
    if not args or not is_valid_url(args[0]):
        await update.message.reply_text(
            f"❌ {sc('invalid url')}. {sc('use')}: <code>/order https://example.com/post 100</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    link = args[0].strip()
    quantity = DEFAULT_QUANTITY

    if len(args) >= 2:
        try:
            quantity = int(args[1])
        except ValueError:
            await update.message.reply_text(
                f"❌ {sc('quantity must be a valid number')}.",
                parse_mode=ParseMode.HTML,
            )
            return

    if quantity <= 0 or quantity > MAX_FREE_QUANTITY:
        await update.message.reply_text(
            f"❌ {sc('quantity must be between')} <code>1</code> {sc('and')} <code>{MAX_FREE_QUANTITY}</code>.",
            parse_mode=ParseMode.HTML,
        )
        return

    lock = user_locks.setdefault(user.id, asyncio.Lock())
    if lock.locked():
        await update.message.reply_text(
            f"⏳ {sc('your previous order is still processing')}.",
            parse_mode=ParseMode.HTML,
        )
        return

    async with lock:
        now = time.monotonic()
        elapsed = now - last_order_ts.get(user.id, 0.0)
        if elapsed < COOLDOWN_SECONDS:
            remaining = int(COOLDOWN_SECONDS - elapsed)
            await update.message.reply_text(
                f"⏱️ {sc('cooldown active')}: {sc('wait')} <code>{remaining}s</code>.",
                parse_mode=ParseMode.HTML,
            )
            return

        last_order_ts[user.id] = time.monotonic()
        order_id = f"NV-{uuid.uuid4().hex[:8].upper()}"
        orders_db[order_id] = {
            "user_id": user.id,
            "link": link,
            "quantity": quantity,
            "status": "Pending",
        }

        await update.message.reply_text(
            f"<blockquote><b>✅ {sc('order queued')}</b></blockquote>\n\n"
            f"• <b>{sc('order id')}:</b> <code>{order_id}</code>\n"
            f"• <b>{sc('quantity')}:</b> <code>{quantity}</code>\n"
            f"• <b>{sc('status')}:</b> <b>{sc('pending')}</b>\n"
            f"• <b>{sc('check')}:</b> <code>/status {order_id}</code>",
            parse_mode=ParseMode.HTML,
        )

        await send_log(
            context,
            "NEW_ORDER",
            f"• {sc('user')}: <code>{user.id}</code> (@{user.username or 'none'})\n"
            f"• {sc('order id')}: <code>{order_id}</code>\n"
            f"• {sc('qty')}: <code>{quantity}</code>\n"
            f"• {sc('link')}: {link}",
        )


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    await send_log(
        context,
        "ALL_CMD",
        f"• {sc('command')}: <code>/status</code>\n"
        f"• {sc('user')}: <code>{update.effective_user.id}</code> (@{update.effective_user.username or 'none'})",
    )

    if not await ensure_fsb(update, context):
        return

    if not context.args:
        await update.message.reply_text(
            f"{sc('usage')}: <code>/status &lt;order_id&gt;</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    order_id = context.args[0].strip().upper()
    record = orders_db.get(order_id)
    if not record:
        await update.message.reply_text(
            f"❌ {sc('order id not found')}.",
            parse_mode=ParseMode.HTML,
        )
        return

    await update.message.reply_text(
        f"<blockquote><b>📦 {sc('order status')}</b></blockquote>\n\n"
        f"• <b>{sc('order id')}:</b> <code>{order_id}</code>\n"
        f"• <b>{sc('status')}:</b> <b>{sc(str(record['status']))}</b>\n"
        f"• <b>{sc('quantity')}:</b> <code>{record['quantity']}</code>\n"
        f"• <b>{sc('link')}:</b> {record['link']}",
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
    )


async def complete_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return

    actor = update.effective_user
    await send_log(
        context,
        "ALL_CMD",
        f"• {sc('command')}: <code>/complete</code>\n"
        f"• {sc('user')}: <code>{actor.id}</code> (@{actor.username or 'none'})",
    )

    if not is_admin(actor.id):
        await update.message.reply_text(
            f"⛔ {sc('admin only command')}.",
            parse_mode=ParseMode.HTML,
        )
        return

    if not context.args:
        await update.message.reply_text(
            f"{sc('usage')}: <code>/complete &lt;order_id&gt;</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    order_id = context.args[0].strip().upper()
    record = orders_db.get(order_id)
    if not record:
        await update.message.reply_text(
            f"❌ {sc('order id')} <code>{order_id}</code> {sc('not found')}.",
            parse_mode=ParseMode.HTML,
        )
        return

    record["status"] = "Completed"
    target_user_id = int(record["user_id"])

    await update.message.reply_text(
        f"✅ {sc('order')} <code>{order_id}</code> {sc('marked completed')}.",
        parse_mode=ParseMode.HTML,
    )

    try:
        await context.bot.send_message(
            chat_id=target_user_id,
            text=(
                f"<blockquote><b>🎉 {sc('order completed')}</b></blockquote>\n\n"
                f"• <b>{sc('order id')}:</b> <code>{order_id}</code>\n"
                f"• <b>{sc('quantity')}:</b> <code>{record['quantity']}</code>\n"
                f"• <b>{sc('link')}:</b> {record['link']}"
            ),
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.warning("Failed to notify user %s: %s", target_user_id, exc)

    await send_log(
        context,
        "ORDER_COMPLETED",
        f"• {sc('admin')}: <code>{actor.id}</code> (@{actor.username or 'none'})\n"
        f"• {sc('order id')}: <code>{order_id}</code>\n"
        f"• {sc('user id')}: <code>{target_user_id}</code>\n"
        f"• {sc('qty')}: <code>{record['quantity']}</code>",
    )


async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.from_user:
        return

    user = query.from_user
    data = query.data or ""

    await send_log(
        context,
        "ALL_CB",
        f"• {sc('callback')}: <code>{data}</code>\n"
        f"• {sc('user')}: <code>{user.id}</code> (@{user.username or 'none'})",
    )

    if data == "verify_fsb":
        if await is_user_subscribed(context, user.id):
            await query.answer(sc("verified!"), show_alert=False)
            try:
                await query.message.delete()
            except Exception:
                pass
            if query.message:
                try:
                    await query.message.reply_photo(
                        photo=START_IMAGE_URL,
                        caption=start_caption_text(),
                        parse_mode=ParseMode.HTML,
                        reply_markup=build_start_keyboard(),
                    )
                except Exception:
                    await query.message.reply_text(
                        start_caption_text(),
                        parse_mode=ParseMode.HTML,
                        reply_markup=build_start_keyboard(),
                    )
        else:
            await query.answer(
                sc("please join the channel first!"),
                show_alert=True,
            )

    elif data == "open_help_guide":
        await query.answer()
        if query.message:
            await query.message.reply_text(
                f"{help_menu_text()}\n\n{full_guide_text()}",
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )


async def track_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    my_member: ChatMemberUpdated | None = update.my_chat_member
    if not my_member:
        return

    chat = my_member.chat
    actor = my_member.from_user
    old_status = my_member.old_chat_member.status
    new_status = my_member.new_chat_member.status

    was_in = old_status in (
        ChatMemberStatus.MEMBER,
        ChatMemberStatus.ADMINISTRATOR,
        ChatMemberStatus.RESTRICTED,
    )
    is_in = new_status in (
        ChatMemberStatus.MEMBER,
        ChatMemberStatus.ADMINISTRATOR,
        ChatMemberStatus.RESTRICTED,
    )

    if not was_in and is_in:
        await send_log(
            context,
            "ADD_ME",
            f"• {sc('action')}: <b>{sc('bot added to chat')}</b>\n"
            f"• {sc('chat')}: <b>{chat.title or 'Unknown'}</b> (<code>{chat.id}</code>, <code>{chat.type}</code>)\n"
            f"• {sc('by')}: <code>{actor.id}</code> (@{actor.username or 'none'})",
        )
    elif was_in and not is_in:
        await send_log(
            context,
            "LEAVE",
            f"• {sc('action')}: <b>{sc('bot removed or left chat')}</b>\n"
            f"• {sc('chat')}: <b>{chat.title or 'Unknown'}</b> (<code>{chat.id}</code>, <code>{chat.type}</code>)\n"
            f"• {sc('by')}: <code>{actor.id}</code> (@{actor.username or 'none'})",
        )
    else:
        await send_log(
            context,
            "ALL_MEMBER",
            f"• {sc('chat')}: <b>{chat.title or 'Unknown'}</b> (<code>{chat.id}</code>)\n"
            f"• {sc('status')}: <code>{old_status}</code> -> <code>{new_status}</code>\n"
            f"• {sc('by')}: <code>{actor.id}</code> (@{actor.username or 'none'})",
        )


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN set karein.")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("guide", guide_cmd))
    app.add_handler(CommandHandler("order", order_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("complete", complete_cmd))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(ChatMemberHandler(track_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))

    logger.info("NOVA SMM Panel Bot (@%s) started...", BOT_USERNAME)
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()
