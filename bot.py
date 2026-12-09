import asyncio
import os
import re
import logging
import threading
from flask import Flask
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import FSInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from core.extractor import extract_all, extract_script_direct, extract_lore_from_existing_chat

# ================= НАСТРОЙКИ =================
# Берем токен и ID из переменных окружения Render
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
BASE_PATH = os.path.dirname(os.path.abspath(__file__))
# =============================================

GLOBAL_TOKEN = ""
user_states = {}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# --- Заглушка для облачного сервера ---
app = Flask(__name__)
@app.route('/')
def health_check():
    return "Bot is running!", 200

def run_flask():
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))
# --------------------------------------

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer("👋 Привет! Я бот для скачивания карточек с JanitorAI.\nКидай ссылку на бота, лорбук или чат!")

@dp.message(Command("set_token"))
async def cmd_set_token(message: types.Message):
    global GLOBAL_TOKEN
    if message.from_user.id != ADMIN_ID:
        return
    text = message.text.replace("/set_token", "").strip()
    if text:
        GLOBAL_TOKEN = text
        await message.answer("✅ Токен обновлен!")

@dp.message(F.text.contains("janitorai.com"))
async def handle_url(message: types.Message):
    global GLOBAL_TOKEN
    if not GLOBAL_TOKEN:
        await message.answer("⚠️ Админ еще не обновил токен.")
        return
    if message.from_user.id in user_states:
        await message.answer("⏳ Вы уже скачиваете файл. Подождите.")
        return

    url = message.text

    # 1. Лорбук по ссылке
    if "/scripts/" in url:
        m = re.search(r'/scripts/([0-9a-fA-F\-]{36})', url)
        if m:
            user_states[message.from_user.id] = True
            msg = await message.answer("⏳ Скачиваю открытый лорбук...")
            try:
                res = await asyncio.to_thread(extract_script_direct, m.group(1), BASE_PATH, GLOBAL_TOKEN)
                await msg.edit_text(f"📦 {res}")
                await send_files(message, os.path.join(BASE_PATH, 'exports', 'Standalone_Scripts'))
            except Exception as e:
                await msg.edit_text(f"❌ Ошибка: {e}")
            finally:
                del user_states[message.from_user.id]

    # 2. Лор из чата
    elif "/chats/" in url:
        m = re.search(r'/chats/(\d+)', url)
        if m:
            user_states[message.from_user.id] = True
            msg = await message.answer("⏳ Вытягиваю лор из чата (около 3 минут)...")
            try:
                res = await asyncio.to_thread(extract_lore_from_existing_chat, m.group(1), BASE_PATH, GLOBAL_TOKEN)
                await msg.edit_text(f"📦 {res}")
                await send_files(message, os.path.join(BASE_PATH, 'exports', f"Chat_Lore_{m.group(1)[:8]}"))
            except Exception as e:
                await msg.edit_text(f"❌ Ошибка: {e}")
            finally:
                del user_states[message.from_user.id]

    # 3. Карточка персонажа
    else:
        m = re.search(r'([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})', url)
        if not m:
            await message.answer("❌ Не могу найти ID в ссылке.")
            return
        char_id = m.group(1)
        
        builder = InlineKeyboardBuilder()
        builder.button(text="🟢 Открытая карточка", callback_data=f"mode_public_none_{char_id}")
        builder.button(text="🔴 Закрытая карточка", callback_data=f"mode_private_none_{char_id}")
        builder.button(text="🟢 Откр. + Откр. Лор", callback_data=f"mode_public_public_{char_id}")
        builder.button(text="🔴 Закр. + Закр. Лор", callback_data=f"mode_private_private_{char_id}")
        builder.adjust(1)
        await message.answer("⚙️ Что качаем?", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("mode_"))
async def handle_mode(callback: types.CallbackQuery):
    global GLOBAL_TOKEN
    data = callback.data.split("_")
    card_mode, lore_mode, char_id = data[1], data[2], data[3]
    user_id = callback.from_user.id

    if user_id in user_states:
        await callback.answer("⏳ Подождите!", show_alert=True)
        return

    user_states[user_id] = True
    await callback.message.edit_text("⏳ Скачиваю...")
    
    try:
        res = await asyncio.to_thread(
            extract_all, char_id, BASE_PATH, custom_token=GLOBAL_TOKEN, 
            card_mode=card_mode, lore_mode=lore_mode, keyword_method='nlp', manual_keywords='', llm_config=None
        )
        await callback.message.edit_text(f"📦 {res}")
        safe_name = res.split('[')[1].split(']')[0] if '[' in res else 'Exported_Bot'
        safe_name = "".join(c for c in safe_name if c.isalnum() or c in (' ', '_', '-')).strip()
        await send_files(callback.message, os.path.join(BASE_PATH, 'exports', safe_name))
    except Exception as e:
        await callback.message.edit_text(f"❌ Ошибка: {e}")
    finally:
        del user_states[user_id]

async def send_files(message: types.Message, target_dir: str):
    if not os.path.exists(target_dir): return
    files = []
    for root, _, filenames in os.walk(target_dir):
        for f in filenames:
            if f.endswith('.json') or f.endswith('.png'):
                files.append(os.path.join(root, f))
    files.sort(key=os.path.getmtime, reverse=True)
    for f in files[:2]:
        await message.answer_document(FSInputFile(f))

if __name__ == '__main__':
    # Запускаем Flask в фоне (нужно для Render)
    threading.Thread(target=run_flask, daemon=True).start()
    # Запускаем бота
    print("Бот запущен!")
    dp.run_polling(bot)
