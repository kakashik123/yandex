import logging
import asyncio
import os
import sqlite3
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from yandex_music import Client

# Настройки
TG_TOKEN = '8715599495:AAHVvmvOmp00UtraS-IqPhigk9_uJmDZ_Co'
os.environ['no_proxy'] = '*' # Исправление для Windows

bot = Bot(token=TG_TOKEN)
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)

# --- Работа с БД ---
def init_db():
    conn = sqlite3.connect('users.db')
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users 
                   (user_id INTEGER PRIMARY KEY, token TEXT)''')
    conn.commit()
    conn.close()

def save_token(user_id, token):
    conn = sqlite3.connect('users.db')
    cur = conn.cursor()
    cur.execute('REPLACE INTO users (user_id, token) VALUES (?, ?)', (user_id, token))
    conn.commit()
    conn.close()

def get_token(user_id):
    conn = sqlite3.connect('users.db')
    cur = conn.cursor()
    cur.execute('SELECT token FROM users WHERE user_id = ?', (user_id,))
    res = cur.fetchone()
    conn.close()
    return res[0] if res else None

def delete_token(user_id):
    conn = sqlite3.connect('users.db')
    cur = conn.cursor()
    cur.execute('DELETE FROM users WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()

# --- Состояния и Клавиатуры ---
class AuthStates(StatesGroup):
    wait_token = State()

def get_auth_kb():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🔑 Ввести токен", callback_data="start_auth"))
    return builder.as_markup()

def get_main_menu():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="❤️ Мне нравится", callback_data="dl_liked"))
    builder.row(types.InlineKeyboardButton(text="📂 Мои плейлисты", callback_data="show_playlists"))
    builder.row(types.InlineKeyboardButton(text="🗑 Сбросить данные", callback_data="reset_token"))
    return builder.as_markup()

# --- Обработчики ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    token = get_token(message.from_user.id)
    if token:
        await message.answer("✅ Вы авторизованы и данные сохранены!", reply_markup=get_main_menu())
    else:
        await message.answer("Привет! Для работы мне нужен ваш токен Яндекс Музыки.", reply_markup=get_auth_kb())

@dp.callback_query(F.data == "start_auth")
async def ask_token(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(AuthStates.wait_token)
    await callback.message.answer("Пришлите ваш токен ответным сообщением:")
    await callback.answer()

@dp.message(AuthStates.wait_token)
async def process_token(message: types.Message, state: FSMContext):
    token = message.text.strip()
    try:
        # Проверка токена перед сохранением
        client = Client(token).init()
        save_token(message.from_user.id, token)
        await state.clear()
        await message.answer(f"✅ Успешно! Аккаунт: {client.account_status().account.login}", reply_markup=get_main_menu())
    except Exception:
        await message.answer("❌ Ошибка! Токен не подходит. Попробуйте еще раз.")

@dp.callback_query(F.data == "reset_token")
async def reset_token(callback: types.CallbackQuery):
    delete_token(callback.from_user.id)
    await callback.message.edit_text("Данные удалены. Используйте /start для новой настройки.")

@dp.callback_query(F.data == "show_playlists")
async def list_playlists(callback: types.CallbackQuery):
    token = get_token(callback.from_user.id)
    if not token: return
    
    client = Client(token).init()
    playlists = client.users_playlists_list()
    
    builder = InlineKeyboardBuilder()
    for pl in playlists:
        builder.row(types.InlineKeyboardButton(text=f"🎵 {pl.title}", callback_data=f"dl_pl_{pl.kind}"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="to_main"))
    await callback.message.edit_text("Ваши плейлисты:", reply_markup=builder.as_markup())

@dp.callback_query(F.data == "to_main")
async def to_main(callback: types.CallbackQuery):
    await callback.message.edit_text("Выберите действие:", reply_markup=get_main_menu())

@dp.callback_query(F.data.startswith("dl_"))
async def download_handler(callback: types.CallbackQuery):
    token = get_token(callback.from_user.id)
    if not token: return
    
    await callback.answer("⏳ Собираю список...")
    client = Client(token).init()
    data = callback.data
    
    try:
        if data == "dl_liked":
            title = "Liked"
            # ИСПРАВЛЕНИЕ: Для лайков fetch_tracks() сразу возвращает список объектов Track
            tracks = client.users_likes_tracks().fetch_tracks()
        else:
            kind = data.split("_")[2]
            pl = client.users_playlists(kind)
            title = pl.title
            # Здесь всё верно: в плейлистах лежат PlaylistItem, у которых есть .track
            tracks = [item.track for item in pl.fetch_tracks()]

        filename = f"list_{callback.from_user.id}.txt"
        with open(filename, "w", encoding="utf-8") as f:
            for t in tracks:
                # Проверяем, есть ли артисты, чтобы не вылетела новая ошибка
                artists = ", ".join([a.name for a in t.artists]) if t.artists else "Unknown Artist"
                f.write(f"{artists} — {t.title}\n")

        await callback.message.answer_document(types.FSInputFile(filename, filename=f"{title}.txt"))
        os.remove(filename)
    except Exception as e:
        await callback.message.answer(f"Ошибка: {e}")

async def main():
    init_db() # Создаем базу при запуске
    await dp.start_polling(bot)

if __name__ == "__main__":

    asyncio.run(main())


