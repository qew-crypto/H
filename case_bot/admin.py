from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import ADMIN_IDS
from database import (
    set_luck_event, update_balance, get_all_users_count,
    get_top_users, create_promo, get_user
)

router = Router()


class AdminStates(StatesGroup):
    waiting_luck_multiplier = State()
    waiting_luck_duration = State()
    waiting_give_user = State()
    waiting_give_amount = State()
    waiting_promo_code = State()
    waiting_promo_reward = State()
    waiting_promo_uses = State()
    waiting_broadcast = State()


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🍀 Ивент удачи", callback_data="adm_luck"),
         InlineKeyboardButton(text="💰 Выдать монеты", callback_data="adm_give")],
        [InlineKeyboardButton(text="🎟 Создать промо", callback_data="adm_promo"),
         InlineKeyboardButton(text="📊 Статистика", callback_data="adm_stats")],
        [InlineKeyboardButton(text="🏆 Топ игроков", callback_data="adm_top"),
         InlineKeyboardButton(text="📢 Рассылка", callback_data="adm_broadcast")],
    ])


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer("⚙️ <b>Админ-панель</b>", reply_markup=admin_kb(), parse_mode="HTML")


# --- Ивент удачи ---
@router.callback_query(F.data == "adm_luck")
async def adm_luck(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.edit_text(
        "🍀 <b>Ивент удачи</b>\n\nВведите множитель (например: 2, 5, 1000000):",
        parse_mode="HTML"
    )
    await state.set_state(AdminStates.waiting_luck_multiplier)
    await callback.answer()


@router.message(AdminStates.waiting_luck_multiplier)
async def process_luck_mult(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        mult = float(message.text.replace(",", "."))
        if mult <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите положительное число!")
        return
    await state.update_data(luck_mult=mult)
    await message.answer(f"Множитель: x{mult}\nТеперь введите длительность в секундах (60 = 1 мин, 3600 = 1 час):")
    await state.set_state(AdminStates.waiting_luck_duration)


@router.message(AdminStates.waiting_luck_duration)
async def process_luck_dur(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        dur = int(message.text)
        if dur <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите целое положительное число!")
        return
    data = await state.get_data()
    mult = data["luck_mult"]
    set_luck_event(mult, dur)
    await message.answer(
        f"✅ Ивент удачи запущен!\n🍀 Множитель: x{mult}\n⏱ Длительность: {dur} сек.",
        reply_markup=admin_kb()
    )
    await state.clear()


# --- Выдать монеты ---
@router.callback_query(F.data == "adm_give")
async def adm_give(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.edit_text("💰 Введите ID пользователя:")
    await state.set_state(AdminStates.waiting_give_user)
    await callback.answer()


@router.message(AdminStates.waiting_give_user)
async def process_give_user(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        uid = int(message.text)
    except ValueError:
        await message.answer("❌ Введите числовой ID!")
        return
    user = get_user(uid)
    if not user:
        await message.answer("❌ Пользователь не найден!")
        return
    await state.update_data(give_user=uid)
    await message.answer(f"Пользователь найден: {user['username'] or uid}\nВведите сумму:")
    await state.set_state(AdminStates.waiting_give_amount)


@router.message(AdminStates.waiting_give_amount)
async def process_give_amount(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        amount = int(message.text)
    except ValueError:
        await message.answer("❌ Введите целое число!")
        return
    data = await state.get_data()
    uid = data["give_user"]
    update_balance(uid, amount)
    await message.answer(
        f"✅ Выдано {amount} монет пользователю {uid}",
        reply_markup=admin_kb()
    )
    await state.clear()


# --- Промокод ---
@router.callback_query(F.data == "adm_promo")
async def adm_promo(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.edit_text("🎟 Введите код промокода:")
    await state.set_state(AdminStates.waiting_promo_code)
    await callback.answer()


@router.message(AdminStates.waiting_promo_code)
async def process_promo_code(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(promo_code=message.text.strip())
    await message.answer("Введите награду (количество монет):")
    await state.set_state(AdminStates.waiting_promo_reward)


@router.message(AdminStates.waiting_promo_reward)
async def process_promo_reward(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        reward = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return
    await state.update_data(promo_reward=reward)
    await message.answer("Введите макс. количество использований:")
    await state.set_state(AdminStates.waiting_promo_uses)


@router.message(AdminStates.waiting_promo_uses)
async def process_promo_uses(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        uses = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return
    data = await state.get_data()
    create_promo(data["promo_code"], data["promo_reward"], uses)
    await message.answer(
        f"✅ Промокод создан!\n📝 Код: {data['promo_code']}\n💰 Награда: {data['promo_reward']}\n🔢 Макс. использований: {uses}",
        reply_markup=admin_kb()
    )
    await state.clear()


# --- Статистика ---
@router.callback_query(F.data == "adm_stats")
async def adm_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    count = get_all_users_count()
    await callback.message.edit_text(
        f"📊 <b>Статистика</b>\n\n👥 Всего пользователей: {count}",
        parse_mode="HTML",
        reply_markup=admin_kb()
    )
    await callback.answer()


# --- Топ ---
@router.callback_query(F.data == "adm_top")
async def adm_top(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        return
    top = get_top_users(10)
    text = "🏆 <b>Топ игроков:</b>\n\n"
    for i, u in enumerate(top, 1):
        text += f"{i}. {u['username'] or u['user_id']} — {u['balance']} 💰\n"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=admin_kb())
    await callback.answer()


# --- Рассылка ---
@router.callback_query(F.data == "adm_broadcast")
async def adm_broadcast(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    await callback.message.edit_text("📢 Введите текст рассылки (HTML):")
    await state.set_state(AdminStates.waiting_broadcast)
    await callback.answer()


@router.message(AdminStates.waiting_broadcast)
async def process_broadcast(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    from database import get_db
    with get_db() as conn:
        rows = conn.execute("SELECT user_id FROM users").fetchall()
    sent = 0
    for row in rows:
        try:
            await message.bot.send_message(row["user_id"], message.text, parse_mode="HTML")
            sent += 1
        except Exception:
            pass
    await message.answer(f"✅ Рассылка завершена. Отправлено: {sent}", reply_markup=admin_kb())
    await state.clear()
