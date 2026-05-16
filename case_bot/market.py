from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from config import MARKET_FEE, AUCTION_FEE
from database import (
    get_inventory, get_item, get_balance, update_balance,
    create_listing, get_listings, get_listing, remove_listing, transfer_item,
    create_auction, get_active_auctions, get_auction, place_bid, close_auction
)

router = Router()


class MarketStates(StatesGroup):
    waiting_sell_item_id = State()
    waiting_sell_price = State()
    waiting_buy_id = State()
    waiting_auction_item_id = State()
    waiting_auction_start_price = State()
    waiting_auction_duration = State()
    waiting_bid_auction_id = State()
    waiting_bid_amount = State()


def market_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Смотреть рынок", callback_data="market_browse"),
         InlineKeyboardButton(text="📤 Продать", callback_data="market_sell")],
        [InlineKeyboardButton(text="🏛 Аукционы", callback_data="auction_browse"),
         InlineKeyboardButton(text="🔨 Создать аукцион", callback_data="auction_create")],
        [InlineKeyboardButton(text="🛍 Купить (ID)", callback_data="market_buy"),
         InlineKeyboardButton(text="💸 Ставка (ID)", callback_data="auction_bid")],
    ])


@router.message(Command("market", "shop"))
async def cmd_market(message: Message):
    await message.answer(
        "🏪 <b>Рынок и Аукцион</b>\n\n"
        "Здесь вы можете покупать и продавать предметы за игровую валюту.\n"
        f"Комиссия рынка: {MARKET_FEE}% | Комиссия аукциона: {AUCTION_FEE}%",
        parse_mode="HTML",
        reply_markup=market_kb()
    )


@router.callback_query(F.data == "open_market")
async def cb_market(callback: CallbackQuery):
    await callback.message.edit_text(
        "🏪 <b>Рынок и Аукцион</b>\n\n"
        f"Комиссия рынка: {MARKET_FEE}% | Комиссия аукциона: {AUCTION_FEE}%",
        parse_mode="HTML",
        reply_markup=market_kb()
    )
    await callback.answer()


# --- Просмотр рынка ---
@router.callback_query(F.data == "market_browse")
async def cb_browse(callback: CallbackQuery):
    listings = get_listings(15)
    if not listings:
        await callback.message.edit_text(
            "🛒 Рынок пуст! Будьте первым продавцом.",
            reply_markup=market_kb()
        )
        await callback.answer()
        return

    text = "🛒 <b>Рынок — последние лоты:</b>\n\n"
    for l in listings:
        text += f"🆔 <code>{l['id']}</code> | {l['item_name']} ({l['item_rarity']}) — {l['price']} 💰\n"

    text += "\nДля покупки нажмите '🛍 Купить (ID)'"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=market_kb())
    await callback.answer()


# --- Продажа ---
@router.callback_query(F.data == "market_sell")
async def cb_sell(callback: CallbackQuery, state: FSMContext):
    items = get_inventory(callback.from_user.id)
    if not items:
        await callback.answer("У вас нет предметов для продажи!", show_alert=True)
        return
    text = "📤 <b>Ваши предметы:</b>\n\n"
    for item in items[:15]:
        text += f"🆔 <code>{item['id']}</code> | {item['item_name']} — {item['item_value']} 💰\n"
    text += "\nВведите ID предмета для продажи:"
    await callback.message.edit_text(text, parse_mode="HTML")
    await state.set_state(MarketStates.waiting_sell_item_id)
    await callback.answer()


@router.message(MarketStates.waiting_sell_item_id)
async def process_sell_item(message: Message, state: FSMContext):
    try:
        item_id = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return
    item = get_item(item_id)
    if not item or item["user_id"] != message.from_user.id:
        await message.answer("❌ Предмет не найден или не ваш!")
        return
    await state.update_data(sell_item_id=item_id)
    await message.answer(f"Продаём: {item['item_name']}\nВведите цену (монеты):")
    await state.set_state(MarketStates.waiting_sell_price)


@router.message(MarketStates.waiting_sell_price)
async def process_sell_price(message: Message, state: FSMContext):
    try:
        price = int(message.text)
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите положительное число!")
        return
    data = await state.get_data()
    item_id = data["sell_item_id"]
    create_listing(message.from_user.id, item_id, price)
    await message.answer(f"✅ Лот выставлен на рынок за {price} 💰!", reply_markup=market_kb())
    await state.clear()


# --- Покупка ---
@router.callback_query(F.data == "market_buy")
async def cb_buy(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text("🛍 Введите ID лота для покупки:")
    await state.set_state(MarketStates.waiting_buy_id)
    await callback.answer()


@router.message(MarketStates.waiting_buy_id)
async def process_buy(message: Message, state: FSMContext):
    try:
        listing_id = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return
    listing = get_listing(listing_id)
    if not listing:
        await message.answer("❌ Лот не найден!")
        await state.clear()
        return
    if listing["seller_id"] == message.from_user.id:
        await message.answer("❌ Нельзя купить свой лот!")
        await state.clear()
        return
    bal = get_balance(message.from_user.id)
    if bal < listing["price"]:
        await message.answer(f"❌ Недостаточно средств! Нужно {listing['price']}, у вас {bal}")
        await state.clear()
        return

    # Совершаем покупку
    fee = int(listing["price"] * MARKET_FEE / 100)
    seller_gets = listing["price"] - fee

    update_balance(message.from_user.id, -listing["price"])
    update_balance(listing["seller_id"], seller_gets)
    transfer_item(listing["item_id"], message.from_user.id)
    remove_listing(listing_id)

    await message.answer(
        f"✅ Куплено: {listing['item_name']} за {listing['price']} 💰\n"
        f"(Комиссия: {fee} 💰)",
        reply_markup=market_kb()
    )
    await state.clear()


# --- Аукционы ---
@router.callback_query(F.data == "auction_browse")
async def cb_auctions(callback: CallbackQuery):
    auctions = get_active_auctions(15)
    if not auctions:
        await callback.message.edit_text("🏛 Нет активных аукционов.", reply_markup=market_kb())
        await callback.answer()
        return

    import time
    text = "🏛 <b>Активные аукционы:</b>\n\n"
    for a in auctions:
        remaining = a["ends_at"] - int(time.time())
        mins = remaining // 60
        text += (
            f"🆔 <code>{a['id']}</code> | {a['item_name']} ({a['item_rarity']})\n"
            f"   💰 Текущая: {a['current_price']} | ⏱ Осталось: {mins} мин\n\n"
        )
    text += "Для ставки нажмите '💸 Ставка (ID)'"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=market_kb())
    await callback.answer()


@router.callback_query(F.data == "auction_create")
async def cb_auction_create(callback: CallbackQuery, state: FSMContext):
    items = get_inventory(callback.from_user.id)
    if not items:
        await callback.answer("У вас нет предметов!", show_alert=True)
        return
    text = "🔨 <b>Создать аукцион</b>\n\nВаши предметы:\n"
    for item in items[:15]:
        text += f"🆔 <code>{item['id']}</code> | {item['item_name']} — {item['item_value']} 💰\n"
    text += "\nВведите ID предмета:"
    await callback.message.edit_text(text, parse_mode="HTML")
    await state.set_state(MarketStates.waiting_auction_item_id)
    await callback.answer()


@router.message(MarketStates.waiting_auction_item_id)
async def process_auction_item(message: Message, state: FSMContext):
    try:
        item_id = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return
    item = get_item(item_id)
    if not item or item["user_id"] != message.from_user.id:
        await message.answer("❌ Предмет не найден или не ваш!")
        return
    await state.update_data(auction_item_id=item_id)
    await message.answer("Введите стартовую цену:")
    await state.set_state(MarketStates.waiting_auction_start_price)


@router.message(MarketStates.waiting_auction_start_price)
async def process_auction_price(message: Message, state: FSMContext):
    try:
        price = int(message.text)
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите положительное число!")
        return
    await state.update_data(auction_price=price)
    await message.answer("Введите длительность в минутах (1-1440):")
    await state.set_state(MarketStates.waiting_auction_duration)


@router.message(MarketStates.waiting_auction_duration)
async def process_auction_duration(message: Message, state: FSMContext):
    try:
        dur = int(message.text)
        if dur < 1 or dur > 1440:
            raise ValueError
    except ValueError:
        await message.answer("❌ От 1 до 1440 минут!")
        return
    data = await state.get_data()
    create_auction(message.from_user.id, data["auction_item_id"], data["auction_price"], dur * 60)
    await message.answer(
        f"✅ Аукцион создан!\n💰 Старт: {data['auction_price']}\n⏱ Длительность: {dur} мин",
        reply_markup=market_kb()
    )
    await state.clear()


# --- Ставки ---
@router.callback_query(F.data == "auction_bid")
async def cb_bid(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text("💸 Введите ID аукциона:")
    await state.set_state(MarketStates.waiting_bid_auction_id)
    await callback.answer()


@router.message(MarketStates.waiting_bid_auction_id)
async def process_bid_id(message: Message, state: FSMContext):
    try:
        auction_id = int(message.text)
    except ValueError:
        await message.answer("❌ Введите число!")
        return
    import time
    auction = get_auction(auction_id)
    if not auction or not auction["active"] or auction["ends_at"] <= int(time.time()):
        await message.answer("❌ Аукцион не найден или завершён!")
        await state.clear()
        return
    if auction["seller_id"] == message.from_user.id:
        await message.answer("❌ Нельзя ставить на свой аукцион!")
        await state.clear()
        return
    await state.update_data(bid_auction_id=auction_id, bid_current=auction["current_price"])
    await message.answer(
        f"Аукцион: {auction['item_name']}\nТекущая ставка: {auction['current_price']} 💰\n\n"
        f"Введите вашу ставку (больше {auction['current_price']}):"
    )
    await state.set_state(MarketStates.waiting_bid_amount)


@router.message(MarketStates.waiting_bid_amount)
async def process_bid_amount(message: Message, state: FSMContext):
    data = await state.get_data()
    try:
        amount = int(message.text)
        if amount <= data["bid_current"]:
            await message.answer(f"❌ Ставка должна быть больше {data['bid_current']}!")
            return
    except ValueError:
        await message.answer("❌ Введите число!")
        return

    bal = get_balance(message.from_user.id)
    if bal < amount:
        await message.answer(f"❌ Недостаточно средств! У вас: {bal}")
        await state.clear()
        return

    place_bid(data["bid_auction_id"], message.from_user.id, amount)
    await message.answer(
        f"✅ Ставка принята: {amount} 💰!",
        reply_markup=market_kb()
    )
    await state.clear()
