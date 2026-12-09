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
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
BASE_PATH = os.path.dirname(os.path.abspath(__file__))
# =============================================

# Хранилище токенов пользователей (в памяти)
# ВНИМАНИЕ: При перезагрузке сервера Render они слетят!
USER_TOKENS = {}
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
    await message.answer(
        "👋 Привет! Я бот для скачивания карточек и лорбуков с JanitorAI.\n\n"
        "🔑 **Шаг 1:** Отправь мне свой токен командой:\n"
        "`/token твой_токен_от_janitor`\n\n"
        "🔗 **Шаг 2:** Просто кинь мне ссылку на бота, лорбук или чат!\n\n"
        "❓ Если не знаешь, где взять токен, напиши `/help`."
    )

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(
        "🔍 **Как получить токен JanitorAI:**\n"
        "1. Зайди на janitorai.com с компьютера.\n"
        "2. Нажми `F12` (откроются инструменты разработчика).\n"
        "3. Перейди во вкладку `Network` (Сеть), выбери `Fetch/XHR` и обнови страницу (F5).\n"
        "4. Кликни на любой запрос (например, `auth` или `profiles`).\n"
        "5. Справа найди раздел `Request Headers` (Заголовки запроса).\n"
        "6. Найди строку `Authorization: Bearer ...` и скопируй всё, что идет ПОСЛЕ слова `Bearer `.\n"
        "7. Отправь мне этот длинный текст командой: `/token скопированный_токен`\n\n"
        "*(Если ты пользуешься моим десктопным приложением, просто нажми там кнопку «Токен из браузера», скопируй его и пришли сюда).*"
    )

@dp.message(Command("token"))
async def cmd_token(message: types.Message):
    text = message.text.replace("/token", "").strip()
    if not text:
        await message.answer("❌ Ты не вставила токен. Напиши: `/token eyJhbG...`")
        return
    
    # Сохраняем токен конкретно для этого пользователя
    USER_TOKENS[message.from_user.id] = text
    await message.answer("✅ Твой токен сохранен! Теперь можешь кидать ссылки на ботов.")

@dp.message(F.text.contains("janitorai.com"))
async def handle_url(message: types.Message):
    user_id = message.from_user.id
    if user_id not in USER_TOKENS:
        await message.answer("⚠️ Сначала отправь мне свой токен командой `/token твой_токен` (или напиши `/help`, чтобы узнать как его получить).")
        return
    if user_id in user_states:
        await message.answer("⏳ Вы уже скачиваете файл. Подождите.")
        return

    url = message.text
    token = USER_TOKENS[user_id] # Берем токен именно этого пользователя

    # 1. Лорбук по ссылке
    if "/scripts/" in url:
        m = re.search(r'/scripts/([0-9a-fA-F\-]{36})', url)
        if m:
            user_states[user_id] = True
            msg = await message.answer("⏳ Скачиваю открытый лорбук...")
            try:
                res = await asyncio.to_thread(extract_script_direct, m.group(1), BASE_PATH, token)
                await msg.edit_text(f"📦 {res}")
                await send_files(message, os.path.join(BASE_PATH, 'exports', 'Standalone_Scripts'))
            except Exception as e:
                await msg.edit_text(f"❌ Ошибка: {e}")
            finally:
                del user_states[user_id]

    # 2. Лор из чата
    elif "/chats/" in url:
        m = re.search(r'/chats/(\d+)', url)
        if m:
            user_states[user_id] = True
            msg = await message.answer("⏳ Вытягиваю лор из чата (около 3 минут)...")
            try:
                res = await asyncio.to_thread(extract_lore_from_existing_chat, m.group(1), BASE_PATH, token)
                await msg.edit_text(f"📦 {res}")
                await send_files(message, os.path.join(BASE_PATH, 'exports', f"Chat_Lore_{m.group(1)[:8]}"))
            except Exception as e:
                await msg.edit_text(f"❌ Ошибка: {e}")
            finally:
                del user_states[user_id]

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
    user_id = callback.from_user.id
    if user_id not in USER_TOKENS:
        await callback.answer("Сначала отправь токен!", show_alert=True)
        return

    data = callback.data.split("_")
    card_mode, lore_mode, char_id = data[1], data[2], data[3]
    token = USER_TOKENS[user_id]

    if user_id in user_states:
        await callback.answer("⏳ Подождите!", show_alert=True)
        return

    user_states[user_id] = True
    await callback.message.edit_text("⏳ Скачиваю...")
    
    try:
        res = await asyncio.to_thread(
            extract_all, char_id, BASE_PATH, custom_token=token, 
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
    threading.Thread(target=run_flask, daemon=True).start()
    print("Бот запущен!")
    dp.run_polling(bot)
