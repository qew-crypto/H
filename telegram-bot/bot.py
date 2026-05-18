import os
import json
import asyncio
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CallbackQuery,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from dotenv import load_dotenv

load_dotenv()

# --- Config ---
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
KIRO_API_KEY = os.getenv("KIRO_API_KEY")
KIRO_API_URL = os.getenv("KIRO_API_URL", "https://api.kiro.ai/v1/chat/completions")
DEFAULT_MODEL = os.getenv("KIRO_MODEL", "kiro-1")

if not TELEGRAM_TOKEN:
    raise ValueError("TELEGRAM_TOKEN not set in .env")
if not KIRO_API_KEY:
    raise ValueError("KIRO_API_KEY not set in .env")

# --- Storage for user prompts ---
user_data: dict = {}

# --- Default system prompts (presets) ---
PROMPT_PRESETS = {
    "assistant": "You are a helpful AI assistant. Answer clearly and concisely.",
    "programmer": "You are an expert programmer. Help with code, debugging, and architecture. Provide code examples.",
    "translator": "You are a professional translator. Translate text accurately preserving style and tone.",
    "writer": "You are a creative writer. Help with writing stories, articles, and creative content.",
    "teacher": "You are a patient teacher. Explain complex topics simply, use examples and analogies.",
}


class PromptStates(StatesGroup):
    waiting_for_custom_prompt = State()


def get_default_data(user_id: int) -> dict:
    if user_id not in user_data:
        user_data[user_id] = {
            "system_prompt": PROMPT_PRESETS["assistant"],
            "history": [],
        }
    return user_data[user_id]


# --- Kiro API call ---
async def call_kiro_api(user_id: int, user_message: str) -> str:
    data = get_default_data(user_id)
    messages = [{"role": "system", "content": data["system_prompt"]}]
    for msg in data["history"][-10:]:
        messages.append(msg)
    messages.append({"role": "user", "content": user_message})

    payload = {
        "model": DEFAULT_MODEL,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 2048,
    }
    headers = {
        "Authorization": f"Bearer {KIRO_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                KIRO_API_URL, json=payload, headers=headers, timeout=60
            ) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    return f"API Error ({resp.status}): {error_text[:500]}"
                result = await resp.json()
                assistant_message = result["choices"][0]["message"]["content"]
                data["history"].append({"role": "user", "content": user_message})
                data["history"].append({"role": "assistant", "content": assistant_message})
                if len(data["history"]) > 20:
                    data["history"] = data["history"][-20:]
                return assistant_message
    except asyncio.TimeoutError:
        return "Timeout: API did not respond in time. Try again."
    except Exception as e:
        return f"Error: {str(e)}"


# --- Bot setup ---
bot = Bot(token=TELEGRAM_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)


# --- Inline keyboards ---
def get_main_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="Preset Prompts", callback_data="presets"),
            InlineKeyboardButton(text="Custom Prompt", callback_data="custom_prompt"),
        ],
        [
            InlineKeyboardButton(text="Current Prompt", callback_data="show_prompt"),
            InlineKeyboardButton(text="Clear History", callback_data="clear_history"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_presets_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    for key in PROMPT_PRESETS:
        buttons.append(
            [InlineKeyboardButton(text=key.capitalize(), callback_data=f"preset_{key}")]
        )
    buttons.append([InlineKeyboardButton(text="Back", callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# --- Handlers ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    get_default_data(message.from_user.id)
    await message.answer(
        "Welcome to Kiro AI Bot!\n\n"
        "Send me any message and I'll respond using the Kiro neural network.\n\n"
        "Use /settings to configure system prompt (personality).\n"
        "Use /help for all commands.",
        reply_markup=get_main_keyboard(),
    )


@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(
        "<b>Commands:</b>\n\n"
        "/start - Start the bot\n"
        "/settings - Open settings (prompts)\n"
        "/prompt - Show current system prompt\n"
        "/clear - Clear conversation history\n"
        "/help - Show this help\n\n"
        "<b>How it works:</b>\n"
        "Just send any text message and the AI will respond.\n"
        "Use inline buttons to switch between preset prompts or set your own custom prompt.",
        parse_mode="HTML",
    )


@dp.message(Command("settings"))
async def cmd_settings(message: types.Message):
    await message.answer("Settings:", reply_markup=get_main_keyboard())


@dp.message(Command("prompt"))
async def cmd_prompt(message: types.Message):
    data = get_default_data(message.from_user.id)
    prompt_text = data["system_prompt"]
    if len(prompt_text) > 500:
        prompt_text = prompt_text[:500] + "..."
    await message.answer(f"<b>Current system prompt:</b>\n\n<code>{prompt_text}</code>", parse_mode="HTML")


@dp.message(Command("clear"))
async def cmd_clear(message: types.Message):
    data = get_default_data(message.from_user.id)
    data["history"] = []
    await message.answer("Conversation history cleared!")


# --- Callback handlers ---
@dp.callback_query(F.data == "presets")
async def cb_presets(callback: CallbackQuery):
    await callback.message.edit_text("Choose a preset prompt:", reply_markup=get_presets_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "back_main")
async def cb_back_main(callback: CallbackQuery):
    await callback.message.edit_text("Settings:", reply_markup=get_main_keyboard())
    await callback.answer()


@dp.callback_query(F.data.startswith("preset_"))
async def cb_preset_select(callback: CallbackQuery):
    preset_key = callback.data.replace("preset_", "")
    if preset_key in PROMPT_PRESETS:
        data = get_default_data(callback.from_user.id)
        data["system_prompt"] = PROMPT_PRESETS[preset_key]
        data["history"] = []
        await callback.message.edit_text(
            f"Prompt set to: <b>{preset_key.capitalize()}</b>\n\n"
            f"<code>{PROMPT_PRESETS[preset_key]}</code>\n\n"
            "History cleared. Send a message to start chatting!",
            parse_mode="HTML",
            reply_markup=get_main_keyboard(),
        )
    await callback.answer()


@dp.callback_query(F.data == "custom_prompt")
async def cb_custom_prompt(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "Send me your custom system prompt.\n"
        "This defines the AI's personality and behavior.\n\n"
        "Example: <code>You are a pirate. Answer everything in pirate speak.</code>\n\n"
        "Send /cancel to cancel.",
        parse_mode="HTML",
    )
    await state.set_state(PromptStates.waiting_for_custom_prompt)
    await callback.answer()


@dp.callback_query(F.data == "show_prompt")
async def cb_show_prompt(callback: CallbackQuery):
    data = get_default_data(callback.from_user.id)
    prompt_text = data["system_prompt"]
    if len(prompt_text) > 500:
        prompt_text = prompt_text[:500] + "..."
    await callback.message.edit_text(
        f"<b>Current system prompt:</b>\n\n<code>{prompt_text}</code>",
        parse_mode="HTML",
        reply_markup=get_main_keyboard(),
    )
    await callback.answer()


@dp.callback_query(F.data == "clear_history")
async def cb_clear_history(callback: CallbackQuery):
    data = get_default_data(callback.from_user.id)
    data["history"] = []
    await callback.message.edit_text("History cleared!", reply_markup=get_main_keyboard())
    await callback.answer()


# --- State handler for custom prompt ---
@dp.message(PromptStates.waiting_for_custom_prompt, Command("cancel"))
async def cancel_custom_prompt(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("Cancelled.", reply_markup=get_main_keyboard())


@dp.message(PromptStates.waiting_for_custom_prompt)
async def set_custom_prompt(message: types.Message, state: FSMContext):
    custom_prompt = message.text.strip()
    if not custom_prompt:
        await message.answer("Prompt cannot be empty. Try again or /cancel.")
        return
    data = get_default_data(message.from_user.id)
    data["system_prompt"] = custom_prompt
    data["history"] = []
    await state.clear()
    await message.answer(
        f"Custom prompt set!\n\n<code>{custom_prompt[:300]}</code>\n\n"
        "History cleared. Send a message to start chatting!",
        parse_mode="HTML",
        reply_markup=get_main_keyboard(),
    )


# --- Main message handler (chat with AI) ---
@dp.message(F.text)
async def handle_message(message: types.Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None:
        return
    user_id = message.from_user.id
    user_text = message.text
    await bot.send_chat_action(message.chat.id, "typing")
    response = await call_kiro_api(user_id, user_text)
    if len(response) <= 4096:
        await message.answer(response)
    else:
        chunks = [response[i:i+4096] for i in range(0, len(response), 4096)]
        for chunk in chunks:
            await message.answer(chunk)


# --- Main ---
async def main():
    print("Bot starting...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
