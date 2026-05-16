from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database import get_user, get_inventory, get_balance, use_promo, get_luck_multiplier

router = Router()


class PromoState(StatesGroup):
    waiting_code = State()


def profile_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎒 Инвентарь", callback_data="my_inventory"),
         InlineKeyboardButton(text="🏆 Топ", callback_data="show_top")],
        [InlineKeyboardButton(text="🎟 Промокод", callback_data="enter_promo")],
    ])


@router.message(Command("profile", "me"))
async def cmd_profile(message: Message):
    user = get_user(message.from_user.id)
    if not user:
        await message.answer("❌ Вы не зарегистрированы. Введите /start")
        return

    mult = get_luck_multiplier()
    luck_text = f"\n🍀 Активен ивент удачи: x{mult}" if mult > 1.0 else ""

    text = (
        f"👤 <b>Профиль</b>\n\n"
        f"🆔 ID: <code>{user['user_id']}</code>\n"
        f"👤 Имя: {user['username'] or 'Не указано'}\n"
        f"💰 Баланс: {user['balance']}\n"
        f"📦 Открыто кейсов: {user['total_opened']}\n"
        f"💎 Всего заработано: {user['total_earned']}"
        f"{luck_text}"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=profile_kb())


@router.callback_query(F.data == "my_profile")
async def cb_profile(callback: CallbackQuery):
    user = get_user(callback.from_user.id)
    if not user:
        await callback.answer("Сначала /start")
        return

    mult = get_luck_multiplier()
    luck_text = f"\n🍀 Активен ивент удачи: x{mult}" if mult > 1.0 else ""

    text = (
        f"👤 <b>Профиль</b>\n\n"
        f"🆔 ID: <code>{user['user_id']}</code>\n"
        f"👤 Имя: {user['username'] or 'Не указано'}\n"
        f"💰 Баланс: {user['balance']}\n"
        f"📦 Открыто кейсов: {user['total_opened']}\n"
        f"💎 Всего заработано: {user['total_earned']}"
        f"{luck_text}"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=profile_kb())
    await callback.answer()


@router.callback_query(F.data == "my_inventory")
async def cb_inventory(callback: CallbackQuery):
    items = get_inventory(callback.from_user.id)
    if not items:
        await callback.message.edit_text(
            "🎒 <b>Инвентарь пуст</b>\n\nОткрой кейс, чтобы получить предметы!",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="my_profile")]
            ])
        )
        await callback.answer()
        return

    text = "🎒 <b>Ваш инвентарь:</b>\n\n"
    for item in items[:20]:
        text += f"• [{item['id']}] {item['item_name']} ({item['item_rarity']}) — {item['item_value']} 💰\n"

    if len(items) > 20:
        text += f"\n...и ещё {len(items) - 20} предметов"

    await callback.message.edit_text(
        text, parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="my_profile")]
        ])
    )
    await callback.answer()


@router.callback_query(F.data == "show_top")
async def cb_top(callback: CallbackQuery):
    from database import get_top_users
    top = get_top_users(10)
    text = "🏆 <b>Топ-10 игроков:</b>\n\n"
    for i, u in enumerate(top, 1):
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
        text += f"{medal} {u['username'] or u['user_id']} — {u['balance']} 💰\n"

    await callback.message.edit_text(
        text, parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="my_profile")]
        ])
    )
    await callback.answer()


# --- Промокод ---
@router.callback_query(F.data == "enter_promo")
async def cb_promo(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text("🎟 Введите промокод:")
    await state.set_state(PromoState.waiting_code)
    await callback.answer()


@router.message(PromoState.waiting_code)
async def process_promo(message: Message, state: FSMContext):
    code = message.text.strip()
    reward, msg = use_promo(message.from_user.id, code)
    if reward:
        await message.answer(f"✅ Промокод активирован! Получено: {reward} 💰")
    else:
        await message.answer(f"❌ {msg}")
    await state.clear()


@router.message(Command("balance", "bal"))
async def cmd_balance(message: Message):
    bal = get_balance(message.from_user.id)
    await message.answer(f"💰 Ваш баланс: {bal}")
