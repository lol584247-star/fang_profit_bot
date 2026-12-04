import asyncio
import sqlite3
import os
from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# --- НАСТРОЙКИ ---
BOT_TOKEN = os.getenv("BOT_TOKEN", "9126241211:AAEl3J1KXzZzie8L2ueGmGcV8j1bu0do0Rc")
OWNER_ID = int(os.getenv("OWNER_ID", "6996438891"))
CHANNEL_ID = -1005915231902 

DB_PATH = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "/tmp")
DB_FILE = os.path.join(DB_PATH, "fang_profit.db")
PHOTO_URL = "https://i.ibb.co/v4CJ7kF3/8836aa22-bd82-41e0-85a9-8afc20f046ec.webp"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())
router = Router()
dp.include_router(router)

# --- БАЗА ДАННЫХ ---
conn = sqlite3.connect(DB_FILE, check_same_thread=False)
cur = conn.cursor()
cur.execute("""CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY)""")
cur.execute("""CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    nft_links TEXT,
    wallet TEXT,
    status TEXT,
    nft_photos TEXT,
    chat_photos TEXT
)""")
cur.execute("""CREATE TABLE IF NOT EXISTS stats (user_id INTEGER PRIMARY KEY, count INTEGER DEFAULT 0)""")
conn.commit()

msg_storage = {}

class Form(StatesGroup):
    waiting_nft = State()
    waiting_nft_photo = State()
    waiting_chat_photo = State()
    waiting_username = State()
    waiting_wallet = State()

# --- УТИЛИТЫ ---
async def try_delete(msg):
    try: await msg.delete()
    except: pass

async def safe_edit_photo(call: CallbackQuery, caption: str, reply_markup=None):
    try:
        await call.message.edit_caption(caption=caption, reply_markup=reply_markup, parse_mode="HTML")
    except Exception:
        await try_delete(call.message)
        msg = await call.message.answer_photo(photo=PHOTO_URL, caption=caption, reply_markup=reply_markup, parse_mode="HTML")
        msg_storage[call.from_user.id] = msg.message_id

async def is_subscribed(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception:
        return False

def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Профит", callback_data="start_profit")]
    ])

def back_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← Назад", callback_data="back_main")]
    ])

def admin_kb(app_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Обработано", callback_data=f"processed_{app_id}")]
    ])

# --- СТАРТ ---
@router.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
    conn.commit()

    if not await is_subscribed(uid):
        return

    text = 'Привет, нажми кнопку "Профит" ниже, если хочешь подать заявку на получение 90% от проведённой сделки.'
    msg = await message.answer_photo(photo=PHOTO_URL, caption=text, reply_markup=main_kb())
    msg_storage[uid] = msg.message_id

@router.callback_query(F.data == "back_main")
async def back_main(call: CallbackQuery, state: FSMContext):
    await state.clear()
    text = 'Привет, нажми кнопку "Профит" ниже, если хочешь подать заявку на получение 90% от проведённой сделки.'
    await safe_edit_photo(call, text, main_kb())

@router.callback_query(F.data == "start_profit")
async def start_profit(call: CallbackQuery, state: FSMContext):
    await safe_edit_photo(call, "Пришлите ссылку на NFT, с которым была проведена сделка...", back_kb())
    await state.set_state(Form.waiting_nft)

# --- ПОШАГОВАЯ ПОДАЧА ---
@router.message(Form.waiting_nft)
async def process_nft_link(message: Message, state: FSMContext):
    uid = message.from_user.id
    link = message.text.strip()
    
    if not (link.startswith("http") or link.startswith("t.me")):
        await message.answer("Неверная форма заявки. Пришлите корректную ссылку.")
        return

    await state.update_data(nft_links=link)
    await try_delete(message)

    # Удаляем старое сообщение бота
    try: await bot.delete_message(message.chat.id, msg_storage.get(uid))
    except: pass

    msg = await message.answer_photo(photo=PHOTO_URL, caption="Пришлите скриншоты, подтверждающие передачу NFT (можно несколько)...", reply_markup=back_kb())
    msg_storage[uid] = msg.message_id
    await state.set_state(Form.waiting_nft_photo)

@router.message(Form.waiting_nft_photo, F.photo)
async def process_nft_photo(message: Message, state: FSMContext):
    uid = message.from_user.id
    photo_id = message.photo[-1].file_id
    
    data = await state.get_data()
    nft_photos = data.get("nft_photos", [])
    nft_photos.append(photo_id)
    await state.update_data(nft_photos=nft_photos)
    
    await try_delete(message)

    # Проверяем, не отправляли ли мы уже сообщение с просьбой о фото чата
    # Если сообщение уже есть, просто обновляем его (чтобы не спамить), иначе создаем новое
    msg_id = msg_storage.get(uid)
    if msg_id:
        try:
            await bot.edit_message_caption(chat_id=message.chat.id, message_id=msg_id, caption="Пришлите скриншоты чата с мамонтом (можно несколько)...", reply_markup=back_kb())
            return
        except Exception:
            pass # Если не удалось отредактировать (например, сообщение уже другое), создаем новое

    try: await bot.delete_message(message.chat.id, msg_id)
    except: pass

    msg = await message.answer_photo(photo=PHOTO_URL, caption="Пришлите скриншоты чата с мамонтом (можно несколько)...", reply_markup=back_kb())
    msg_storage[uid] = msg.message_id
    await state.set_state(Form.waiting_chat_photo)

@router.message(Form.waiting_chat_photo, F.photo)
async def process_chat_photo(message: Message, state: FSMContext):
    uid = message.from_user.id
    photo_id = message.photo[-1].file_id
    
    data = await state.get_data()
    chat_photos = data.get("chat_photos", [])
    chat_photos.append(photo_id)
    await state.update_data(chat_photos=chat_photos)
    
    await try_delete(message)

    # Аналогично, проверяем, не отправляли ли мы уже сообщение про юзернейм
    msg_id = msg_storage.get(uid)
    if msg_id:
        try:
            await bot.edit_message_caption(chat_id=message.chat.id, message_id=msg_id, caption="Напишите ваш юзернейм...", reply_markup=back_kb())
            return
        except Exception:
            pass

    try: await bot.delete_message(message.chat.id, msg_id)
    except: pass

    msg = await message.answer_photo(photo=PHOTO_URL, caption="Напишите ваш юзернейм...", reply_markup=back_kb())
    msg_storage[uid] = msg.message_id
    await state.set_state(Form.waiting_username)

@router.message(Form.waiting_username)
async def process_username(message: Message, state: FSMContext):
    uid = message.from_user.id
    username = message.text.strip()
    if not username.startswith("@"):
        await message.answer("Неверная форма. Юзернейм должен начинаться с @.")
        return
    
    await state.update_data(username=username)
    await try_delete(message)

    try: await bot.delete_message(message.chat.id, msg_storage.get(uid))
    except: pass

    msg = await message.answer_photo(photo=PHOTO_URL, caption="Укажите ваш крипто кошелёк...", reply_markup=back_kb())
    msg_storage[uid] = msg.message_id
    await state.set_state(Form.waiting_wallet)

@router.message(Form.waiting_wallet)
async def process_wallet(message: Message, state: FSMContext):
    uid = message.from_user.id
    wallet = message.text.strip()
    await state.update_data(wallet=wallet)
    data = await state.get_data()
    await state.clear()

    await try_delete(message)
    try: await bot.delete_message(message.chat.id, msg_storage.get(uid))
    except: pass

    nft_photos_str = ",".join(data.get("nft_photos", []))
    chat_photos_str = ",".join(data.get("chat_photos", []))

    cur.execute("""INSERT INTO applications (user_id, username, nft_links, wallet, status, nft_photos, chat_photos) 
                   VALUES (?, ?, ?, ?, 'new', ?, ?)""", 
                (uid, data.get('username'), data.get('nft_links'), wallet, nft_photos_str, chat_photos_str))
    conn.commit()
    app_id = cur.lastrowid

    msg = await message.answer(f"✅ Заявка на профит отправлена, номер заявки: <b>{app_id}</b>", reply_markup=back_kb(), parse_mode="HTML")
    msg_storage[uid] = msg.message_id

    owner_text = (
        f"🗽 Новая заявка на профит, номер: <b>{app_id}</b>\n\n"
        f"Юз: {data.get('username')}\n"
        f"NFT: {data.get('nft_links')}\n"
        f"Кошелёк: {wallet}"
    )
    await bot.send_message(OWNER_ID, owner_text, reply_markup=admin_kb(app_id), parse_mode="HTML")
    
    for photo in data.get("nft_photos", []):
        await bot.send_photo(OWNER_ID, photo)
    for photo in data.get("chat_photos", []):
        await bot.send_photo(OWNER_ID, photo)

# --- ОБРАБОТКА ---
@router.callback_query(F.data.startswith("processed_"))
async def process_application(call: CallbackQuery):
    if call.from_user.id != OWNER_ID:
        return await call.answer("Нет прав.", show_alert=True)

    app_id = int(call.data.split("_")[1])
    cur.execute("SELECT user_id FROM applications WHERE id=?", (app_id,))
    row = cur.fetchone()
    if not row:
        return await call.answer("Заявка не найдена.", show_alert=True)
    
    user_id = row[0]
    cur.execute("UPDATE applications SET status='processed' WHERE id=?", (app_id,))
    cur.execute("INSERT INTO stats (user_id, count) VALUES (?, 1) ON CONFLICT(user_id) DO UPDATE SET count = count + 1", (OWNER_ID,))
    conn.commit()

    await call.message.edit_text(f"✅ Заявка {app_id} обработана.", reply_markup=None)
    try:
        await bot.send_message(user_id, "⭐ Заявка рассмотрена, средства поступили на ваш крипто кошелёк")
    except Exception: pass

# --- АДМИН-КОМАНДЫ ---
@router.message(Command("ahelp"))
async def ahelp(message: Message):
    if message.from_user.id != OWNER_ID: return
    text = "👑 **Команды владельца:**\n\n🔹 `/sa` — посмотреть количество обработанных заявок.\n🔹 `/setsa` — обнулить счётчик `/sa`.\n🔹 `/poisk номер` — найти заявку по номеру."
    await message.answer(text, parse_mode="Markdown")

@router.message(Command("sa"))
async def sa(message: Message):
    if message.from_user.id != OWNER_ID: return
    cur.execute("SELECT count FROM stats WHERE user_id=?", (OWNER_ID,))
    row = cur.fetchone()
    count = row[0] if row else 0
    await message.answer(f"📊 Вы обработали заявок: **{count}**", parse_mode="Markdown")

@router.message(Command("setsa"))
async def setsa(message: Message):
    if message.from_user.id != OWNER_ID: return
    cur.execute("UPDATE stats SET count=0 WHERE user_id=?", (OWNER_ID,))
    conn.commit()
    await message.answer("✅ Счётчик обработанных заявок обнулён.")

@router.message(Command("poisk"))
async def poisk(message: Message):
    if message.from_user.id != OWNER_ID: return
    parts = message.text.split()
    if len(parts) != 2 or not parts[1].isdigit():
        return await message.answer("Формат: /poisk номер_заявки")
    
    app_id = int(parts[1])
    cur.execute("SELECT username, nft_links, wallet, status, nft_photos, chat_photos FROM applications WHERE id=?", (app_id,))
    row = cur.fetchone()
    if not row:
        return await message.answer("Заявка не найдена.")

    username, nft, wallet, status, nft_photos, chat_photos = row
    status_text = "Обработана" if status == "processed" else "Не обработана"
    text = f"Заявка №{app_id}\nЮз: {username}\nNFT: {nft}\nКошелёк: {wallet}\nСтатус: {status_text}"
    
    if status != "processed":
        await message.answer(text, reply_markup=admin_kb(app_id))
    else:
        await message.answer(text)

    if nft_photos:
        for photo in nft_photos.split(","):
            await message.answer_photo(photo)
    
    if chat_photos:
        for photo in chat_photos.split(","):
            await message.answer_photo(photo)

async def main():
    print("Бот FANG (Профит) запущен...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
