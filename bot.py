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

USER_TOKENS = {}
user_states = {} # Хранит состояния ожидания ввода (ключи, API)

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
        "🔗 **Шаг 2:** Просто кинь мне ссылку на бота, лорбук или чат!"
    )

@dp.message(Command("token"))
async def cmd_token(message: types.Message):
    text = message.text.replace("/token", "").strip()
    if not text:
        await message.answer("❌ Ты не вставила токен. Напиши: `/token eyJhbG...`")
        return
    USER_TOKENS[message.from_user.id] = text
    await message.answer("✅ Твой токен сохранен! Теперь можешь кидать ссылки на ботов.")

@dp.message(F.text.contains("janitorai.com"))
async def handle_url(message: types.Message):
    user_id = message.from_user.id
    if user_id not in USER_TOKENS:
        await message.answer("⚠️ Сначала отправь мне свой токен командой `/token твой_токен`")
        return
    if user_id in user_states:
        await message.answer("⏳ Подождите, идет обработка предыдущего запроса.")
        return

    url = message.text
    token = USER_TOKENS[user_id]

    if "/scripts/" in url:
        m = re.search(r'/scripts/([0-9a-fA-F\-]{36})', url)
        if m:
            user_states[user_id] = {"action": "busy"}
            msg = await message.answer("⏳ Скачиваю открытый лорбук...")
            try:
                res = await asyncio.to_thread(extract_script_direct, m.group(1), BASE_PATH, token)
                await msg.edit_text(f"📦 {res}")
                await send_files(message, os.path.join(BASE_PATH, 'exports', 'Standalone_Scripts'))
            except Exception as e:
                await msg.edit_text(f"❌ Ошибка: {e}")
            finally:
                del user_states[user_id]

    elif "/chats/" in url:
        m = re.search(r'/chats/(\d+)', url)
        if m:
            user_states[user_id] = {"action": "busy"}
            msg = await message.answer("⏳ Вытягиваю лор из чата (около 3 минут)...")
            try:
                res = await asyncio.to_thread(extract_lore_from_existing_chat, m.group(1), BASE_PATH, token)
                await msg.edit_text(f"📦 {res}")
                await send_files(message, os.path.join(BASE_PATH, 'exports', f"Chat_Lore_{m.group(1)[:8]}"))
            except Exception as e:
                await msg.edit_text(f"❌ Ошибка: {e}")
            finally:
                del user_states[user_id]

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
    data = callback.data.split("_")
    card_mode, lore_mode, char_id = data[1], data[2], data[3]

    # Если нужен закрытый лор, спрашиваем, как его вытягивать
    if lore_mode == 'private':
        builder = InlineKeyboardBuilder()
        builder.button(text="✍️ Ручной ввод", callback_data=f"kw_manual_{card_mode}_{char_id}")
        builder.button(text="🤖 Авто (NLP)", callback_data=f"kw_nlp_{card_mode}_{char_id}")
        builder.button(text="🧠 Через LLM (API)", callback_data=f"kw_llm_{card_mode}_{char_id}")
        builder.adjust(1)
        
        await callback.message.edit_text(
            "🔑 **Как будем выбивать закрытый лор?**\n"
            "• **Ручной** — ты сама напишешь ключи.\n"
            "• **Авто** — нейросеть сама придумает слова.\n"
            "• **LLM** — разобьет лор на куски через API.", 
            reply_markup=builder.as_markup()
        )
    else:
        # Для открытого лора запускаем сразу
        await run_extraction(callback.message, user_id, char_id, card_mode, lore_mode, 'nlp', '', None)

# Обработка выбора ключей
@dp.callback_query(F.data.startswith("kw_"))
async def handle_kw_choice(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    data = callback.data.split("_")
    method, card_mode, char_id = data[1], data[2], data[3]

    if method == 'nlp':
        # Запускаем сразу с NLP
        await run_extraction(callback.message, user_id, char_id, card_mode, 'private', 'nlp', '', None)

    elif method == 'manual':
        user_states[user_id] = {"action": "waiting_kw", "char_id": char_id, "card_mode": card_mode}
        await callback.message.edit_text("✍️ **Отправь мне ключевые слова через запятую**\n(Например: `Lyle, Vanessa, Boston`)\n\nЖду твое сообщение...")

    elif method == 'llm':
        user_states[user_id] = {"action": "waiting_llm", "char_id": char_id, "card_mode": card_mode}
        await callback.message.edit_text(
            "🧠 **Отправь настройки API в формате:**\n"
            "`URL, API_KEY, MODEL`\n\n"
            "Пример: `https://api.openai.com/v1, sk-xxxx, gpt-4o-mini`\n\nЖду твое сообщение..."
        )

# Ловим текстовые сообщения (для ввода ключей или API)
@dp.message(F.text & ~F.text.contains("janitorai.com"))
async def handle_text_input(message: types.Message):
    user_id = message.from_user.id
    if user_id not in user_states:
        return # Если ничего не ждем, игнорируем

    state = user_states[user_id]
    token = USER_TOKENS.get(user_id)

    if state["action"] == "waiting_kw":
        manual_kw = message.text.strip()
        char_id = state["char_id"]
        card_mode = state["card_mode"]
        await message.answer(f"✅ Принято! Начинаю выбивать лор по словам: {manual_kw}")
        await run_extraction(message, user_id, char_id, card_mode, 'private', 'manual', manual_kw, None)

    elif state["action"] == "waiting_llm":
        try:
            parts = [p.strip() for p in message.text.split(",")]
            if len(parts) != 3: raise ValueError("Нужно 3 параметра")
            endpoint, api_key, model = parts
            llm_config = {"endpoint": endpoint, "api_key": api_key, "model": model}
            
            char_id = state["char_id"]
            card_mode = state["card_mode"]
            await message.answer("✅ API принято! Начинаю выбивать и разбивать лор...")
            await run_extraction(message, user_id, char_id, card_mode, 'private', 'llm', '', llm_config)
        except Exception:
            await message.answer("❌ Ошибка формата. Отправь строго так:\n`URL, API_KEY, MODEL`")

async def run_extraction(message: types.Message, user_id: int, char_id: str, card_mode: str, lore_mode: str, kw_method: str, manual_kw: str, llm_config: dict):
    if user_id in user_states:
        # Очищаем состояние ожидания, ставим статус "занято"
        user_states[user_id] = {"action": "busy"}
    
    token = USER_TOKENS[user_id]
    msg = await message.answer("⏳ Скачиваю... (если это закрытый лор, может занять до 3 минут)")

    try:
        res = await asyncio.to_thread(
            extract_all, char_id, BASE_PATH, custom_token=token, 
            card_mode=card_mode, lore_mode=lore_mode, 
            keyword_method=kw_method, manual_keywords=manual_kw, llm_config=llm_config
        )
        await msg.edit_text(f"📦 {res}")
        
        # Ищем папку бота и отправляем файлы
        safe_name = res.split('[')[1].split(']')[0] if '[' in res else 'Exported_Bot'
        safe_name = "".join(c for c in safe_name if c.isalnum() or c in (' ', '_', '-')).strip()
        await send_files(msg, os.path.join(BASE_PATH, 'exports', safe_name))
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка: {e}")
    finally:
        if user_id in user_states:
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
