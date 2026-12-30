import asyncio

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

import db
from config import (
    ADMIN_IDS,
    ANNOUNCE_CHAT_ID,
    ANNOUNCE_CHAT_TITLE,
    BOT_TOKEN,
    BOT_USERNAME,
    REQUIRED_CHAT_ID,
    REQUIRED_CHAT_TITLE,
    WEBAPP_URL,
)


def _is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def _require_config() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is required")
    if not WEBAPP_URL:
        raise RuntimeError("WEBAPP_URL is required")


def _webapp_keyboard() -> ReplyKeyboardMarkup:
    button = KeyboardButton(text="Open giveaway", web_app=WebAppInfo(url=WEBAPP_URL))
    return ReplyKeyboardMarkup(keyboard=[[button]], resize_keyboard=True)


class CreateGiveaway(StatesGroup):
    title = State()
    description = State()
    ends_at = State()
    photo = State()


async def cmd_start(message: Message) -> None:
    giveaway = await db.get_active_giveaway()
    if giveaway:
        text = (
            "Active giveaway:\n"
            f"#{giveaway['id']} - {giveaway['title']}\n"
            f"{giveaway['description']}"
        )
    else:
        text = "No active giveaway yet. Please check back later."

    if REQUIRED_CHAT_ID:
        requirement = REQUIRED_CHAT_TITLE or REQUIRED_CHAT_ID
        text += f"\n\nRequirement: subscribe to {requirement}."

    await message.answer(text, reply_markup=_webapp_keyboard())


async def cmd_help(message: Message) -> None:
    text = (
        "Commands:\n"
        "/start - open giveaway\n"
        "/help - show help\n"
        "/id - show your user id\n"
        "/chatid - show forwarded chat id\n"
        "\nAdmin commands:\n"
        "/create - create giveaway (step-by-step)\n"
        "/cancel - cancel creation\n"
        "/announce <id> - publish existing giveaway\n"
        "/activate <id>\n"
        "/close <id>\n"
        "/list\n"
        "/draw <id optional>"
    )
    await message.answer(text)


async def cmd_id(message: Message) -> None:
    await message.answer(f"Your user id: {message.from_user.id}")


async def cmd_chatid(message: Message) -> None:
    chat = message.forward_from_chat
    if not chat:
        await message.answer("Forward a message from the channel/group and run /chatid.")
        return
    await message.answer(f"Chat id: {chat.id}\nTitle: {chat.title}")


async def cmd_create(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer("Not allowed")
        return

    await state.clear()
    await state.set_state(CreateGiveaway.title)
    await message.answer("Название розыгрыша?")


async def cmd_announce(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer("Not allowed")
        return

    payload = (message.caption or message.text or "").partition(" ")[2].strip()
    if not payload:
        await message.answer("Usage: /announce <id> [photo_url]")
        return

    parts = payload.split()
    if not parts[0].isdigit():
        await message.answer("Usage: /announce <id> [photo_url]")
        return

    giveaway_id = int(parts[0])
    photo_url = parts[1] if len(parts) > 1 else None
    photo_file_id = message.photo[-1].file_id if message.photo else None

    giveaway = await db.get_giveaway(giveaway_id)
    if not giveaway:
        await message.answer("Giveaway not found")
        return

    if not ANNOUNCE_CHAT_ID:
        await message.answer(
            "Announcement skipped: set ANNOUNCE_CHAT_ID in .env to post in your channel."
        )
        return

    if not BOT_USERNAME:
        await message.answer(
            "Announcement skipped: set BOT_USERNAME in .env to build the join link."
        )
        return

    try:
        photo_sent = await _announce_giveaway(
            message.bot,
            giveaway["id"],
            giveaway["title"],
            giveaway["description"],
            giveaway["ends_at"],
            photo_url=photo_url,
            photo_file_id=photo_file_id,
        )
        if not photo_sent and (photo_url or photo_file_id):
            await message.answer(
                "Photo could not be posted (invalid URL/type). "
                "Posted without photo."
            )
        await message.answer("Announcement posted.")
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        await message.answer(f"Announcement failed: {exc}")


async def cmd_activate(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer("Not allowed")
        return

    payload = message.text.partition(" ")[2].strip()
    if not payload.isdigit():
        await message.answer("Usage: /activate <id>")
        return

    giveaway_id = int(payload)
    await db.set_active(giveaway_id)
    await message.answer(f"Giveaway #{giveaway_id} is now active")

    if not ANNOUNCE_CHAT_ID:
        await message.answer(
            "Announcement skipped: set ANNOUNCE_CHAT_ID in .env to post in your channel."
        )
        return

    if not BOT_USERNAME:
        await message.answer(
            "Announcement skipped: set BOT_USERNAME in .env to build the join link."
        )
        return

    giveaway = await db.get_giveaway(giveaway_id)
    if not giveaway:
        await message.answer("Announcement skipped: giveaway not found.")
        return

    try:
        await _announce_giveaway(
            message.bot,
            giveaway["id"],
            giveaway["title"],
            giveaway["description"],
            giveaway["ends_at"],
        )
        await message.answer("Announcement posted.")
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        await message.answer(f"Announcement failed: {exc}")


async def cmd_close(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer("Not allowed")
        return

    payload = message.text.partition(" ")[2].strip()
    if not payload.isdigit():
        await message.answer("Usage: /close <id>")
        return

    giveaway_id = int(payload)
    await db.close_giveaway(giveaway_id)
    await message.answer(f"Giveaway #{giveaway_id} closed")


async def cmd_list(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer("Not allowed")
        return

    giveaways = await db.list_giveaways()
    if not giveaways:
        await message.answer("No giveaways found")
        return

    lines = ["Giveaways:"]
    for g in giveaways:
        status = "ACTIVE" if g["is_active"] else "-"
        lines.append(
            f"#{g['id']} [{status}] {g['title']} (entries: {g['entry_count']})"
        )
    await message.answer("\n".join(lines))


async def cmd_draw(message: Message) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer("Not allowed")
        return

    payload = message.text.partition(" ")[2].strip()
    giveaway_id = int(payload) if payload.isdigit() else None

    giveaway = await db.get_giveaway(giveaway_id) if giveaway_id else await db.get_active_giveaway()
    if not giveaway:
        await message.answer("Giveaway not found")
        return

    winner = await db.pick_winner(giveaway["id"])
    if not winner:
        await message.answer("No entries for this giveaway")
        return

    name = winner["full_name"] or "Participant"
    username = winner["username"]
    mention = f"@{username}" if username else name
    await message.answer(f"Winner: {mention}")


async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if not _is_admin(message.from_user.id):
        await message.answer("Not allowed")
        return
    await state.clear()
    await message.answer("Creation canceled.")


async def create_title(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer("Введите название.")
        return
    await state.update_data(title=text)
    await state.set_state(CreateGiveaway.description)
    await message.answer("Описание розыгрыша?")


async def create_description(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer("Введите описание.")
        return
    await state.update_data(description=text)
    await state.set_state(CreateGiveaway.ends_at)
    await message.answer(
        "Дата окончания (когда подведение итогов). Можно текстом. "
        "Если не нужно, отправьте skip."
    )


async def create_ends_at(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    ends_at = None
    if text and text.lower() != "skip":
        ends_at = text
    await state.update_data(ends_at=ends_at)
    await state.set_state(CreateGiveaway.photo)
    await message.answer(
        "Ссылка на фото (https://...). Можно отправить фото. "
        "Если без фото, отправьте skip."
    )


async def create_photo(message: Message, state: FSMContext) -> None:
    photo_file_id = None
    photo_url = None

    if message.photo:
        photo_file_id = message.photo[-1].file_id
    else:
        text = (message.text or "").strip()
        if text and text.lower() != "skip":
            if text.lower().startswith("http"):
                photo_url = text
            else:
                await message.answer("Нужна ссылка на фото или `skip`.")
                return

    data = await state.get_data()
    title = data["title"]
    description = data["description"]
    ends_at = data.get("ends_at")

    giveaway_id = await db.create_giveaway(title, description, ends_at)
    await message.answer(f"Giveaway created: #{giveaway_id}")

    if not ANNOUNCE_CHAT_ID:
        await message.answer(
            "Announcement skipped: set ANNOUNCE_CHAT_ID in .env to post in your channel."
        )
        await state.clear()
        return

    if not BOT_USERNAME:
        await message.answer(
            "Announcement skipped: set BOT_USERNAME in .env to build the join link."
        )
        await state.clear()
        return

    try:
        photo_sent = await _announce_giveaway(
            message.bot,
            giveaway_id,
            title,
            description,
            ends_at,
            photo_url=photo_url,
            photo_file_id=photo_file_id,
        )
        if not photo_sent and (photo_url or photo_file_id):
            await message.answer(
                "Photo could not be posted (invalid URL/type). "
                "Posted without photo."
            )
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        await message.answer(f"Announcement failed: {exc}")

    await state.clear()


def _build_join_url(giveaway_id: int) -> str:
    if BOT_USERNAME:
        return f"https://t.me/{BOT_USERNAME}?startapp=g_{giveaway_id}"
    return WEBAPP_URL


def _announcement_text(title: str, description: str, ends_at: str | None) -> str:
    lines = [f"{title}", "", f"{description}"]
    if ends_at:
        lines += ["", f"Ends at: {ends_at}"]
    if REQUIRED_CHAT_ID:
        requirement = REQUIRED_CHAT_TITLE or REQUIRED_CHAT_ID
        lines += ["", f"Requirement: subscribe to {requirement}."]
    return "\n".join(lines)


async def _announce_giveaway(
    bot: Bot,
    giveaway_id: int,
    title: str,
    description: str,
    ends_at: str | None,
    photo_url: str | None = None,
    photo_file_id: str | None = None,
) -> bool:
    join_url = _build_join_url(giveaway_id)

    button = InlineKeyboardButton(text="Join giveaway", url=join_url)
    markup = InlineKeyboardMarkup(inline_keyboard=[[button]])
    caption = _announcement_text(title, description, ends_at)

    if photo_file_id:
        try:
            await bot.send_photo(
                chat_id=ANNOUNCE_CHAT_ID,
                photo=photo_file_id,
                caption=caption,
                reply_markup=markup,
            )
            return True
        except TelegramBadRequest:
            pass

    if photo_url:
        try:
            await bot.send_photo(
                chat_id=ANNOUNCE_CHAT_ID,
                photo=photo_url,
                caption=caption,
                reply_markup=markup,
            )
            return True
        except TelegramBadRequest:
            pass

    await bot.send_message(
        chat_id=ANNOUNCE_CHAT_ID,
        text=caption,
        reply_markup=markup,
    )
    return False


async def main() -> None:
    _require_config()
    await db.init_db()

    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()

    dp.message.register(cmd_start, Command("start"))
    dp.message.register(cmd_help, Command("help"))
    dp.message.register(cmd_id, Command("id"))
    dp.message.register(cmd_chatid, Command("chatid"))
    dp.message.register(cmd_create, Command("create"))
    dp.message.register(cmd_announce, Command("announce"))
    dp.message.register(cmd_cancel, Command("cancel"))
    dp.message.register(cmd_activate, Command("activate"))
    dp.message.register(cmd_close, Command("close"))
    dp.message.register(cmd_list, Command("list"))
    dp.message.register(cmd_draw, Command("draw"))
    dp.message.register(create_title, CreateGiveaway.title)
    dp.message.register(create_description, CreateGiveaway.description)
    dp.message.register(create_ends_at, CreateGiveaway.ends_at)
    dp.message.register(create_photo, CreateGiveaway.photo)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
