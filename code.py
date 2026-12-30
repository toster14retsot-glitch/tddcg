import asyncio
import logging
import os
import random
import sqlite3

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

# ================= КОНФИГУРАЦИЯ =================
BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", 0))
DB_PATH = "bot_database.db"
# ================================================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()

# ================= РАБОТА С БАЗОЙ ДАННЫХ =================
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                role TEXT DEFAULT 'user',
                tickets INTEGER DEFAULT 0,
                channel_link TEXT DEFAULT 'Не указана'
            )
        """)
        conn.commit()

def register_or_update_user(user_id: int, username: str | None):
    uname = f"@{username}" if username else "Без юзернейма"
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if row:
            cursor.execute(
                "UPDATE users SET username = ? WHERE user_id = ?",
                (uname, user_id),
            )
        else:
            role = "owner" if user_id == OWNER_ID else "user"
            cursor.execute(
                "INSERT INTO users (user_id, username, role, tickets) VALUES (?, ?, ?, 0)",
                (user_id, uname, role),
            )
        conn.commit()

def get_user(user_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        return cursor.fetchone()

def get_all_admins():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE role = 'admin'")
        return cursor.fetchall()

def set_role(user_id: int, role: str):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
        if cursor.fetchone():
            cursor.execute("UPDATE users SET role = ? WHERE user_id = ?", (role, user_id))
        else:
            cursor.execute(
                "INSERT INTO users (user_id, username, role, tickets) VALUES (?, 'Неизвестен', ?, 0)",
                (user_id, role),
            )
        conn.commit()

def add_tickets(user_id: int, amount: int) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT tickets FROM users WHERE user_id = ?", (user_id,))
        row = cursor.fetchone()
        if not row:
            return False
        new_balance = max(0, row[0] + amount)
        cursor.execute("UPDATE users SET tickets = ? WHERE user_id = ?", (new_balance, user_id))
        conn.commit()
        return True

def update_channel_link(user_id: int, link: str):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE users SET channel_link = ? WHERE user_id = ?",
            (link, user_id),
        )
        conn.commit()

def get_role(user_id: int) -> str:
    if user_id == OWNER_ID:
        return "owner"
    user = get_user(user_id)
    return user["role"] if user else "user"

# ================= СОСТОЯНИЯ (FSM) =================
class AdminStates(StatesGroup):
    waiting_add_admin_id = State()
    waiting_remove_admin_id = State()
    waiting_broadcast_text = State()
    waiting_ticket_user_id = State()
    waiting_ticket_amount = State()
    waiting_channel_link = State()

# ================= КЛАВИАТУРЫ =================
def get_main_menu(role: str) -> ReplyKeyboardMarkup:
    if role == "owner":
        buttons = [
            [KeyboardButton(text="👑 Профили админов"), KeyboardButton(text="🎟 Выдать билеты")],
            [KeyboardButton(text="➕ Добавить админа"), KeyboardButton(text="➖ Удалить админа")],
            [KeyboardButton(text="📢 Рассылка админам"), KeyboardButton(text="🪙 Монетка")],
        ]
    elif role == "admin":
        buttons = [
            [KeyboardButton(text="👤 Мой профиль"), KeyboardButton(text="🔗 Изменить канал")],
            [KeyboardButton(text="🪙 Монетка")],
        ]
    else:
        buttons = [
            [KeyboardButton(text="👤 Мой профиль"), KeyboardButton(text="🪙 Монетка")],
        ]
    return ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)

def get_coin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🦅 Орёл", callback_data="coin:heads"),
            InlineKeyboardButton(text="🪙 Решка", callback_data="coin:tails"),
        ]
    ])

# ================= ОБЩИЕ ХЭНДЛЕРЫ =================
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    register_or_update_user(message.from_user.id, message.from_user.username)
    role = get_role(message.from_user.id)

    role_names = {
        "owner": "Владелец",
        "admin": "Администратор",
        "user": "Пользователь",
    }
    await message.answer(
        f"Привет! Ваша роль: <b>{role_names[role]}</b>.\nВыберите действие в меню ниже:",
        parse_mode="HTML",
        reply_markup=get_main_menu(role),
    )

@router.message(F.text == "👤 Мой профиль")
async def show_my_profile(message: Message):
    register_or_update_user(message.from_user.id, message.from_user.username)
    user = get_user(message.from_user.id)
    role = get_role(message.from_user.id)

    if role == "admin":
        text = (
            "<b>👤 Профиль администратора</b>\n\n"
            f"• Юзернейм: {user['username']}\n"
            f"• ID: <code>{user['user_id']}</code>\n"
            f"• Канал: {user['channel_link']}\n"
            f"• Билетов: <b>{user['tickets']}</b>"
        )
    else:
        text = (
            "<b>👤 Ваш профиль</b>\n\n"
            f"• Юзернейм: {user['username']}\n"
            f"• Билетов: <b>{user['tickets']}</b>"
        )
    await message.answer(text, parse_mode="HTML")

# ================= ФУНКЦИОНАЛ АДМИНА (ССЫЛКА НА КАНАЛ) =================
@router.message(F.text == "🔗 Изменить канал")
async def ask_channel_link(message: Message, state: FSMContext):
    if get_role(message.from_user.id) != "admin":
        return
    await state.set_state(AdminStates.waiting_channel_link)
    await message.answer("Отправьте ссылку на ваш Telegram-канал (например, `https://t.me/mychannel`):", parse_mode="Markdown")

@router.message(AdminStates.waiting_channel_link)
async def save_channel_link(message: Message, state: FSMContext):
    link = message.text.strip()
    update_channel_link(message.from_user.id, link)
    await state.clear()
    await message.answer(f"✅ Ссылка на канал обновлена: {link}")

# ================= ФУНКЦИОНАЛ ВЛАДЕЛЬЦА =================
@router.message(F.text == "➕ Добавить админа")
async def ask_add_admin(message: Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        return
    await state.set_state(AdminStates.waiting_add_admin_id)
    await message.answer("Введите Telegram ID пользователя, которого хотите сделать администратором:")

@router.message(AdminStates.waiting_add_admin_id)
async def process_add_admin(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("❌ ID должен быть числом. Попробуйте ещё раз:")
        return
    target_id = int(message.text)
    if target_id == OWNER_ID:
        await message.answer("Вы уже Владелец.")
        await state.clear()
        return
    set_role(target_id, "admin")
    await state.clear()
    await message.answer(f"✅ Пользователь <code>{target_id}</code> назначен администратором.", parse_mode="HTML")
    try:
        await bot.send_message(
            target_id,
            "🎉 Вам выдана роль <b>Администратора</b>! Нажмите /start для обновления меню.",
            parse_mode="HTML",
        )
    except Exception:
        pass

@router.message(F.text == "➖ Удалить админа")
async def ask_remove_admin(message: Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        return
    await state.set_state(AdminStates.waiting_remove_admin_id)
    await message.answer("Введите Telegram ID администратора, которого хотите удалить:")

@router.message(AdminStates.waiting_remove_admin_id)
async def process_remove_admin(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("❌ ID должен быть числом. Попробуйте ещё раз:")
        return
    target_id = int(message.text)
    set_role(target_id, "user")
    await state.clear()
    await message.answer(f"✅ Пользователь <code>{target_id}</code> удалён из администраторов.", parse_mode="HTML")

@router.message(F.text == "👑 Профили админов")
async def list_admin_profiles(message: Message):
    if message.from_user.id != OWNER_ID:
        return
    admins = get_all_admins()
    if not admins:
        await message.answer("Список администраторов пуст.")
        return

    lines = ["<b>📋 Профили всех администраторов:</b>\n"]
    for a in admins:
        lines.append(
            f"• ID: <code>{a['user_id']}</code> | {a['username']}\n"
            f"  Канал: {a['channel_link']}\n"
            f"  Билетов: <b>{a['tickets']}</b>\n"
        )
    await message.answer("\n".join(lines), parse_mode="HTML")

@router.message(F.text == "📢 Рассылка админам")
async def ask_broadcast(message: Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        return
    await state.set_state(AdminStates.waiting_broadcast_text)
    await message.answer("Отправьте сообщение, которое нужно разослать всем администраторам:")

@router.message(AdminStates.waiting_broadcast_text)
async def process_broadcast(message: Message, state: FSMContext):
    admins = get_all_admins()
    await state.clear()
    if not admins:
        await message.answer("Нет администраторов для рассылки.")
        return

    sent = 0
    for a in admins:
        try:
            await bot.send_message(
                a["user_id"],
                f"📢 <b>Сообщение от владельца:</b>\n\n{message.text}",
                parse_mode="HTML",
            )
            sent += 1
        except Exception:
            pass
    await message.answer(f"✅ Рассылка завершена. Доставлено: {sent} из {len(admins)}.")

@router.message(F.text == "🎟 Выдать билеты")
async def ask_ticket_user(message: Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        return
    await state.set_state(AdminStates.waiting_ticket_user_id)
    await message.answer("Введите Telegram ID пользователя или администратора, которому хотите выдать билеты:")

@router.message(AdminStates.waiting_ticket_user_id)
async def ask_ticket_amount(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("❌ ID должен быть числом. Попробуйте ещё раз:")
        return
    target_id = int(message.text)
    if not get_user(target_id):
        await message.answer("❌ Этот пользователь ещё не запускал бота.")
        await state.clear()
        return
    await state.update_data(target_id=target_id)
    await state.set_state(AdminStates.waiting_ticket_amount)
    await message.answer("Введите количество билетов для начисления (целое число):")

@router.message(AdminStates.waiting_ticket_amount)
async def process_ticket_amount(message: Message, state: FSMContext):
    try:
        amount = int(message.text)
    except ValueError:
        await message.answer("❌ Введите целое число:")
        return

    data = await state.get_data()
    target_id = data["target_id"]
    add_tickets(target_id, amount)
    await state.clear()

    user = get_user(target_id)
    await message.answer(
        f"✅ Начислено <b>{amount}</b> билет(ов) пользователю <code>{target_id}</code>.\n"
        f"Текущий баланс: <b>{user['tickets']}</b>",
        parse_mode="HTML",
    )

# ================= МИНИ-ИГРА «МОНЕТКА» =================
@router.message(F.text == "🪙 Монетка")
async def start_coin_game(message: Message):
    register_or_update_user(message.from_user.id, message.from_user.username)
    user = get_user(message.from_user.id)

    if user["tickets"] < 1:
        await message.answer("❌ У вас недостаточно билетов для игры (нужен 1 билет).")
        return

    await message.answer(
        f"🪙 <b>Мини-игра «Монетка»</b>\n"
        f"Стоимость игры: <b>1 билет</b> (у вас: {user['tickets']}).\n"
        f"Выберите сторону:",
        parse_mode="HTML",
        reply_markup=get_coin_keyboard(),
    )

@router.callback_query(F.data.startswith("coin:"))
async def play_coin_game(callback: CallbackQuery):
    user_id = callback.from_user.id
    register_or_update_user(user_id, callback.from_user.username)
    user = get_user(user_id)

    if user["tickets"] < 1:
        await callback.answer("Недостаточно билетов!", show_alert=True)
        return

    # Списываем 1 билет
    add_tickets(user_id, -1)

    choice = callback.data.split(":")[1]
    result = random.choice(["heads", "tails"])  # Ровно 50/50

    names = {"heads": "Орёл 🦅", "tails": "Решка 🪙"}
    role = get_role(user_id)
    role_text = "Администратор" if role == "admin" else ("Владелец" if role == "owner" else "Обычный пользователь")

    if choice == result:
        await callback.message.edit_text(
            f"Вы выбрали: <b>{names[choice]}</b>\n"
            f"Выпало: <b>{names[result]}</b>\n\n"
            f"🎉 <b>Поздравляем, вы выиграли!</b>\n"
            f"Осталось билетов: <b>{user['tickets'] - 1}</b>",
            parse_mode="HTML",
        )
        # Уведомление владельцу
        if user_id != OWNER_ID:
            await bot.send_message(
                OWNER_ID,
                f"🏆 <b>Победа в мини-игре «Монетка»!</b>\n\n"
                f"• ID: <code>{user_id}</code>\n"
                f"• Юзернейм: {user['username']}\n"
                f"• Роль: <b>{role_text}</b>",
                parse_mode="HTML",
            )
    else:
        await callback.message.edit_text(
            f"Вы выбрали: <b>{names[choice]}</b>\n"
            f"Выпало: <b>{names[result]}</b>\n\n"
            f"😔 <b>К сожалению, вы проиграли.</b>\n"
            f"Осталось билетов: <b>{user['tickets'] - 1}</b>",
            parse_mode="HTML",
        )
    await callback.answer()

# ================= ЗАПУСК =================
async def main():
    init_db()
    dp.include_router(router)
    print("Бот запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())