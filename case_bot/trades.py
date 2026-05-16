from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database import (
    get_inventory, get_item, get_user,
    create_trade, get_pending_trades, get_trade,
    update_trade_status, transfer_item
)

router = Router()


class TradeStates(StatesGroup):
    waiting_target_user = State()
    waiting_offer_item = State()
    waiting_request_item = State()
    waiting_accept_id = State()


def trades_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📨 Предложить трейд", callback_data="trade_new"),
         InlineKeyboardButton(text="📬 Входящие трейды", callback_data="trade_inbox")],
        [InlineKeyboardButton(text="◀️ Меню", callback_data="main_menu")],
    ])


@router.message(Command("trade", "trades"))
async def cmd_trades(message: Message):
    pending = get_pending_trades(message.from_user.id)
    text = (
        f"🔄 <b>Трейды</b>\n\n"
        f"📬 Входящих предложений: {len(pending)}\n\n"
        "Трейд — обмен предметами между игроками."
    )
    await message.answer(text, parse_mode="HTML", reply_markup=trades_kb())


@router.callback_query(F.data == "open_trades")
async def cb_trades(callback: CallbackQuery):
    pending = get_pending_trades(callback.from_user.id)
    text = (
        f"🔄 <b>Трейды</b>\n\n"
        f"📬 Входящих предложений: {len(pending)}"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=trades_kb())
    await callback.answer()


# --- Новый трейд ---
@router.callback_query(F.data == "trade_new")
async def cb_new_trade(callback: CallbackQuery, state: FSMContext):
    items = get_inventory(callback.from_user.id)
    if not items:
        await callback.answer("У вас нет предметов для трейда!", show_alert=True)
        return
    await callback.message.edit_text("📨 Введите ID пользователя для трейда:")
    await state.set_state(TradeStates.waiting_target_user)
    await callback.answer()


@router.message(TradeStates.waiting_target_user)
async def process_target_user(message: Message, state: FSMContext):
    try:
        target_id = int(message.text)
    except ValueError:
        await message.answer("❌ Введите числовой ID!")
        return
    if target_id == message.from_user.id:
        await message.answer("❌ Нельзя трейдить с самим собой!")
        return
    target = get_user(target_id)
    if not target:
        await message.answer("❌ Пользователь не найден!")
        return
    await state.update_data(trade_target=target_id)

    items = get_inventory(message.from_user.id)
    text = "Ваши предметы:\n"
    for item in items[:15]:
        text += f"🆔 <code>{item['id']}</code> | {item['item_name']}\n"
    text += "\nВведите ID предмета, который предлагаете:"
    await message.answer(text, parse_mode="HTML")
    await state.set_state(TradeStates.waiting_offer_item)


@router.message(TradeStates.waiting_offer_item)
async def process_offer_item(message: Message, state: FSMContext):
    try:
        item_id = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return
    item = get_item(item_id)
    if not item or item["user_id"] != message.from_user.id:
        await message.answer("❌ Предмет не найден или не ваш!")
        return
    await state.update_data(offer_item=item_id)

    data = await state.get_data()
    target_items = get_inventory(data["trade_target"])
    if not target_items:
        await message.answer("❌ У целевого пользователя нет предметов!")
        await state.clear()
        return

    text = f"Предметы игрока {data['trade_target']}:\n"
    for item in target_items[:15]:
        text += f"🆔 <code>{item['id']}</code> | {item['item_name']}\n"
    text += "\nВведите ID предмета, который хотите получить:"
    await message.answer(text, parse_mode="HTML")
    await state.set_state(TradeStates.waiting_request_item)


@router.message(TradeStates.waiting_request_item)
async def process_request_item(message: Message, state: FSMContext):
    try:
        item_id = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return
    data = await state.get_data()
    item = get_item(item_id)
    if not item or item["user_id"] != data["trade_target"]:
        await message.answer("❌ Предмет не найден или не принадлежит этому игроку!")
        return

    create_trade(message.from_user.id, data["trade_target"], data["offer_item"], item_id)
    await message.answer("✅ Трейд предложен! Ожидайте ответа.", reply_markup=trades_kb())
    await state.clear()


# --- Входящие ---
@router.callback_query(F.data == "trade_inbox")
async def cb_inbox(callback: CallbackQuery, state: FSMContext):
    trades = get_pending_trades(callback.from_user.id)
    if not trades:
        await callback.message.edit_text("📬 Нет входящих трейдов.", reply_markup=trades_kb())
        await callback.answer()
        return

    text = "📬 <b>Входящие трейды:</b>\n\n"
    for t in trades:
        offer = get_item(t["offer_item_id"])
        request = get_item(t["request_item_id"])
        offer_name = offer["item_name"] if offer else "???"
        request_name = request["item_name"] if request else "???"
        text += (
            f"🆔 <code>{t['id']}</code>\n"
            f"   От: {t['from_user']}\n"
            f"   Предлагает: {offer_name}\n"
            f"   Хочет: {request_name}\n\n"
        )
    text += "Введите ID трейда для принятия (или /decline ID для отклонения):"
    await callback.message.edit_text(text, parse_mode="HTML")
    await state.set_state(TradeStates.waiting_accept_id)
    await callback.answer()


@router.message(TradeStates.waiting_accept_id)
async def process_accept(message: Message, state: FSMContext):
    text = message.text.strip()

    # Отклонение
    if text.lower().startswith("/decline"):
        parts = text.split()
        if len(parts) < 2:
            await message.answer("Формат: /decline <ID>")
            return
        try:
            trade_id = int(parts[1])
        except ValueError:
            await message.answer("❌ Введите число!")
            return
        trade = get_trade(trade_id)
        if not trade or trade["to_user"] != message.from_user.id:
            await message.answer("❌ Трейд не найден!")
            await state.clear()
            return
        update_trade_status(trade_id, "declined")
        await message.answer("❌ Трейд отклонён.", reply_markup=trades_kb())
        await state.clear()
        return

    # Принятие
    try:
        trade_id = int(text)
    except ValueError:
        await message.answer("❌ Введите ID трейда!")
        return
    trade = get_trade(trade_id)
    if not trade or trade["to_user"] != message.from_user.id or trade["status"] != "pending":
        await message.answer("❌ Трейд не найден или уже обработан!")
        await state.clear()
        return

    # Проверяем что предметы всё ещё у владельцев
    offer_item = get_item(trade["offer_item_id"])
    request_item = get_item(trade["request_item_id"])

    if not offer_item or offer_item["user_id"] != trade["from_user"]:
        await message.answer("❌ Предмет отправителя больше недоступен!")
        update_trade_status(trade_id, "cancelled")
        await state.clear()
        return
    if not request_item or request_item["user_id"] != trade["to_user"]:
        await message.answer("❌ Ваш предмет больше недоступен!")
        update_trade_status(trade_id, "cancelled")
        await state.clear()
        return

    # Обмен
    transfer_item(trade["offer_item_id"], trade["to_user"])
    transfer_item(trade["request_item_id"], trade["from_user"])
    update_trade_status(trade_id, "completed")

    await message.answer(
        f"✅ Трейд завершён!\n"
        f"Получено: {offer_item['item_name']}\n"
        f"Отдано: {request_item['item_name']}",
        reply_markup=trades_kb()
    )
    await state.clear()
