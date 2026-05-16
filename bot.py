import asyncio
import logging
import re

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove

from config import BOT_TOKEN, ADMIN_ID
from browser import lzt_browser

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


class ListingStates(StatesGroup):
    waiting_for_url = State()
    waiting_for_price = State()


def is_admin(user_id: int) -> bool:
    """Check if user is admin."""
    return user_id == ADMIN_ID


@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет доступа к этому боту.")
        return

    await message.answer(
        "👋 Привет! Я бот для выставления аккаунтов на lzt.market.\n\n"
        "📋 Команды:\n"
        "/login — Войти в lzt.market\n"
        "/list — Выставить аккаунт\n"
        "/status — Статус браузера\n"
        "/screenshot — Сделать скриншот текущей страницы\n"
        "/stop — Остановить браузер"
    )


@dp.message(Command("login"))
async def cmd_login(message: types.Message):
    if not is_admin(message.from_user.id):
        return

    msg = await message.answer("🔄 Запускаю браузер и вхожу в аккаунт...")

    try:
        if not lzt_browser.browser:
            await lzt_browser.start()

        success, text = await lzt_browser.login()
        await msg.edit_text(text)
    except Exception as e:
        await msg.edit_text(f"❌ Ошибка: {str(e)}")


@dp.message(Command("list"))
async def cmd_list(message: types.Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return

    if not lzt_browser.logged_in:
        await message.answer("⚠️ Сначала войдите в аккаунт командой /login")
        return

    await message.answer(
        "🔗 Отправьте ссылку на страницу добавления аккаунта:\n"
        "(Пример: https://lzt.market/234930708/goods/add?t=1778959486)",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="❌ Отмена")]],
            resize_keyboard=True
        )
    )
    await state.set_state(ListingStates.waiting_for_url)


@dp.message(ListingStates.waiting_for_url)
async def process_url(message: types.Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=ReplyKeyboardRemove())
        return

    url = message.text.strip()

    # Validate URL
    if not re.match(r'https?://(lzt\.market|funpay\.com|lolz\.live)', url):
        await message.answer("❌ Неверная ссылка. Отправьте ссылку на lzt.market")
        return

    await state.update_data(url=url)
    await message.answer(
        "💰 Введите цену (в рублях):",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="❌ Отмена")]],
            resize_keyboard=True
        )
    )
    await state.set_state(ListingStates.waiting_for_price)


@dp.message(ListingStates.waiting_for_price)
async def process_price(message: types.Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=ReplyKeyboardRemove())
        return

    try:
        price = int(message.text.strip())
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите корректную цену (число больше 0)")
        return

    data = await state.get_data()
    url = data["url"]

    await state.clear()

    msg = await message.answer(
        f"🔄 Обрабатываю...\n"
        f"🔗 Ссылка: {url}\n"
        f"💰 Цена: {price}₽\n\n"
        f"⏳ Проверяю аккаунт, это может занять до 2 минут...",
        reply_markup=ReplyKeyboardRemove()
    )

    success, text = await lzt_browser.check_and_list_account(url, price)

    await msg.edit_text(
        f"{'✅' if success else '❌'} Результат:\n\n"
        f"🔗 Ссылка: {url}\n"
        f"💰 Цена: {price}₽\n"
        f"📝 {text}"
    )

    # Send notification
    if success:
        await bot.send_message(
            ADMIN_ID,
            f"🎉 Аккаунт успешно выставлен!\n\n"
            f"🔗 {url}\n"
            f"💰 Цена: {price}₽"
        )


@dp.message(Command("status"))
async def cmd_status(message: types.Message):
    if not is_admin(message.from_user.id):
        return

    status = "🟢 Браузер запущен" if lzt_browser.browser else "🔴 Браузер не запущен"
    login_status = "🟢 Авторизован" if lzt_browser.logged_in else "🔴 Не авторизован"

    await message.answer(f"📊 Статус:\n{status}\n{login_status}")


@dp.message(Command("screenshot"))
async def cmd_screenshot(message: types.Message):
    if not is_admin(message.from_user.id):
        return

    if not lzt_browser.page:
        await message.answer("❌ Браузер не запущен")
        return

    try:
        path = "screenshots/current.png"
        await lzt_browser.page.screenshot(path=path)
        await message.answer_photo(types.FSInputFile(path), caption="📸 Текущая страница")
    except Exception as e:
        await message.answer(f"❌ Ошибка: {str(e)}")


@dp.message(Command("stop"))
async def cmd_stop(message: types.Message):
    if not is_admin(message.from_user.id):
        return

    await lzt_browser.stop()
    await message.answer("🔴 Браузер остановлен.")


async def main():
    logger.info("Starting bot...")

    # Start browser on bot startup
    await lzt_browser.start()
    logger.info("Browser started")

    try:
        await dp.start_polling(bot)
    finally:
        await lzt_browser.stop()


if __name__ == "__main__":
    asyncio.run(main())
