import asyncio
import logging

from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart, Command
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN
from database import init_db, create_user, get_user, get_balance, update_balance, add_to_inventory
from cases import CASES, open_case, get_case_list, RARITY_EMOJI

import admin
import profile as profile_module
import market
import trades

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

main_router = Router()


def main_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎰 Кейсы", callback_data="open_cases"),
         InlineKeyboardButton(text="👤 Профиль", callback_data="my_profile")],
        [InlineKeyboardButton(text="🏪 Рынок", callback_data="open_market"),
         InlineKeyboardButton(text="🔄 Трейды", callback_data="open_trades")],
        [InlineKeyboardButton(text="🏆 Топ", callback_data="show_top"),
         InlineKeyboardButton(text="🎟 Промокод", callback_data="enter_promo")],
    ])


def cases_kb():
    buttons = []
    case_list = get_case_list()
    for i in range(0, len(case_list), 2):
        row = []
        for case in case_list[i:i+2]:
            row.append(InlineKeyboardButton(
                text=f"{case['name']} ({case['price']}💰)",
                callback_data=f"case_{case['key']}"
            ))
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="◀️ Меню", callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@main_router.message(CommandStart())
async def cmd_start(message: Message):
    create_user(message.from_user.id, message.from_user.username or message.from_user.first_name)
    await message.answer(
        f"🎰 <b>Добро пожаловать в Case Bot!</b>\n\n"
        f"Открывай кейсы, торгуй на рынке, участвуй в аукционах и трейдах!\n\n"
        f"💰 Стартовый баланс: 1000 монет\n\n"
        f"<b>Команды:</b>\n"
        f"/cases — Открыть кейсы\n"
        f"/profile — Профиль\n"
        f"/market — Рынок\n"
        f"/trade — Трейды\n"
        f"/balance — Баланс\n"
        f"/top — Топ игроков\n"
        f"/admin — Админ-панель",
        parse_mode="HTML",
        reply_markup=main_menu_kb()
    )


@main_router.callback_query(F.data == "main_menu")
async def cb_main_menu(callback: CallbackQuery):
    await callback.message.edit_text(
        "🎰 <b>Главное меню</b>\n\nВыберите действие:",
        parse_mode="HTML",
        reply_markup=main_menu_kb()
    )
    await callback.answer()


# --- Кейсы ---
@main_router.message(Command("cases"))
async def cmd_cases(message: Message):
    from database import get_luck_multiplier
    mult = get_luck_multiplier()
    luck_text = f"\n🍀 <b>Ивент удачи активен! x{mult}</b>" if mult > 1.0 else ""
    await message.answer(
        f"🎰 <b>Кейсы</b>{luck_text}\n\nВыберите кейс для открытия:",
        parse_mode="HTML",
        reply_markup=cases_kb()
    )


@main_router.callback_query(F.data == "open_cases")
async def cb_cases(callback: CallbackQuery):
    from database import get_luck_multiplier
    mult = get_luck_multiplier()
    luck_text = f"\n🍀 <b>Ивент удачи активен! x{mult}</b>" if mult > 1.0 else ""
    await callback.message.edit_text(
        f"🎰 <b>Кейсы</b>{luck_text}\n\nВыберите кейс:",
        parse_mode="HTML",
        reply_markup=cases_kb()
    )
    await callback.answer()


@main_router.callback_query(F.data.startswith("case_"))
async def cb_open_case(callback: CallbackQuery):
    case_key = callback.data.replace("case_", "")
    case_data = CASES.get(case_key)
    if not case_data:
        await callback.answer("Кейс не найден!", show_alert=True)
        return

    user_id = callback.from_user.id
    bal = get_balance(user_id)
    price = case_data["price"]

    if bal < price:
        await callback.answer(f"Недостаточно монет! Нужно {price}, у вас {bal}", show_alert=True)
        return

    # Списываем
    update_balance(user_id, -price)

    # Открываем
    result = open_case(case_key)
    if not result:
        update_balance(user_id, price)
        await callback.answer("Ошибка открытия!", show_alert=True)
        return

    # Добавляем в инвентарь
    add_to_inventory(user_id, result["name"], result["rarity"], result["value"])

    new_bal = get_balance(user_id)

    text = (
        f"🎰 <b>Открыт: {case_data['name']}</b>\n\n"
        f"{result['emoji']} <b>{result['name']}</b>\n"
        f"📊 Редкость: {result['rarity']}\n"
        f"💰 Стоимость: {result['value']}\n\n"
        f"💳 Баланс: {new_bal}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Ещё раз", callback_data=f"case_{case_key}"),
         InlineKeyboardButton(text="🎰 Все кейсы", callback_data="open_cases")],
        [InlineKeyboardButton(text="💰 Продать сразу", callback_data=f"sell_last_{case_key}"),
         InlineKeyboardButton(text="◀️ Меню", callback_data="main_menu")],
    ])

    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@main_router.callback_query(F.data.startswith("sell_last_"))
async def cb_sell_last(callback: CallbackQuery):
    """Быстрая продажа последнего выпавшего предмета."""
    from database import get_inventory, remove_item
    items = get_inventory(callback.from_user.id)
    if not items:
        await callback.answer("Нет предметов!", show_alert=True)
        return
    last_item = items[-1]
    sell_value = int(last_item["item_value"] * 0.7)  # 70% от стоимости
    remove_item(last_item["id"])
    update_balance(callback.from_user.id, sell_value)
    bal = get_balance(callback.from_user.id)
    await callback.message.edit_text(
        f"💰 Продано: {last_item['item_name']} за {sell_value} монет\n"
        f"💳 Баланс: {bal}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🎰 Кейсы", callback_data="open_cases"),
             InlineKeyboardButton(text="◀️ Меню", callback_data="main_menu")]
        ])
    )
    await callback.answer()


@main_router.message(Command("top"))
async def cmd_top(message: Message):
    from database import get_top_users
    top = get_top_users(10)
    text = "🏆 <b>Топ-10 игроков:</b>\n\n"
    for i, u in enumerate(top, 1):
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f"{i}."
        text += f"{medal} {u['username'] or u['user_id']} — {u['balance']} 💰\n"
    await message.answer(text, parse_mode="HTML")


async def check_auctions():
    """Периодическая проверка завершённых аукционов."""
    import time
    from database import get_db, close_auction, transfer_item, update_balance
    while True:
        await asyncio.sleep(30)
        try:
            with get_db() as conn:
                expired = conn.execute(
                    "SELECT a.*, i.item_name FROM auctions a JOIN inventory i ON a.item_id=i.id WHERE a.active=1 AND a.ends_at <= ?",
                    (int(time.time()),)
                ).fetchall()
                for auction in expired:
                    close_auction(auction["id"])
                    if auction["current_bidder"] and auction["current_bidder"] != 0:
                        # Списываем с победителя
                        update_balance(auction["current_bidder"], -auction["current_price"])
                        # Начисляем продавцу (минус комиссия)
                        from config import AUCTION_FEE
                        fee = int(auction["current_price"] * AUCTION_FEE / 100)
                        update_balance(auction["seller_id"], auction["current_price"] - fee)
                        # Передаём предмет
                        transfer_item(auction["item_id"], auction["current_bidder"])
                        # Уведомления
                        try:
                            await bot.send_message(
                                auction["current_bidder"],
                                f"🏛 Вы выиграли аукцион!\nПредмет: {auction['item_name']}\nЦена: {auction['current_price']} 💰"
                            )
                        except Exception:
                            pass
                        try:
                            await bot.send_message(
                                auction["seller_id"],
                                f"🏛 Ваш аукцион завершён!\nПредмет: {auction['item_name']}\nПродано за: {auction['current_price']} 💰"
                            )
                        except Exception:
                            pass
                    else:
                        # Никто не ставил — возвращаем предмет
                        transfer_item(auction["item_id"], auction["seller_id"])
        except Exception as e:
            logger.error(f"Auction check error: {e}")


async def main():
    init_db()

    dp.include_router(main_router)
    dp.include_router(admin.router)
    dp.include_router(profile_module.router)
    dp.include_router(market.router)
    dp.include_router(trades.router)

    asyncio.create_task(check_auctions())

    logger.info("Bot started!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
