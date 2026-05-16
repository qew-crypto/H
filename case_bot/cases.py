import random
from database import get_luck_multiplier

# Кейсы: название -> {цена, предметы}
# Каждый предмет: {name, rarity, value, chance}
# chance — относительный вес

CASES = {
    "bronze": {
        "name": "🥉 Бронзовый кейс",
        "price": 100,
        "items": [
            {"name": "Монетка", "rarity": "common", "value": 20, "chance": 40},
            {"name": "Старое кольцо", "rarity": "common", "value": 50, "chance": 30},
            {"name": "Серебряная цепь", "rarity": "uncommon", "value": 150, "chance": 18},
            {"name": "Золотой браслет", "rarity": "rare", "value": 300, "chance": 8},
            {"name": "Бриллиантовая брошь", "rarity": "epic", "value": 800, "chance": 3},
            {"name": "Корона древних", "rarity": "legendary", "value": 2000, "chance": 1},
        ]
    },
    "silver": {
        "name": "🥈 Серебряный кейс",
        "price": 300,
        "items": [
            {"name": "Зелье удачи", "rarity": "common", "value": 80, "chance": 35},
            {"name": "Магический свиток", "rarity": "uncommon", "value": 200, "chance": 28},
            {"name": "Зачарованный клинок", "rarity": "uncommon", "value": 400, "chance": 20},
            {"name": "Доспех рыцаря", "rarity": "rare", "value": 800, "chance": 10},
            {"name": "Посох мага", "rarity": "epic", "value": 1500, "chance": 5},
            {"name": "Легендарный артефакт", "rarity": "legendary", "value": 5000, "chance": 2},
        ]
    },
    "gold": {
        "name": "🥇 Золотой кейс",
        "price": 750,
        "items": [
            {"name": "Рубин огня", "rarity": "uncommon", "value": 300, "chance": 30},
            {"name": "Сапфир льда", "rarity": "uncommon", "value": 500, "chance": 25},
            {"name": "Изумруд земли", "rarity": "rare", "value": 1000, "chance": 20},
            {"name": "Аметист тьмы", "rarity": "rare", "value": 1800, "chance": 13},
            {"name": "Алмаз света", "rarity": "epic", "value": 3500, "chance": 8},
            {"name": "Камень бесконечности", "rarity": "legendary", "value": 10000, "chance": 4},
        ]
    },
    "diamond": {
        "name": "💎 Алмазный кейс",
        "price": 2000,
        "items": [
            {"name": "Дракон. чешуя", "rarity": "rare", "value": 1000, "chance": 30},
            {"name": "Крыло феникса", "rarity": "rare", "value": 2000, "chance": 25},
            {"name": "Сердце голема", "rarity": "epic", "value": 4000, "chance": 20},
            {"name": "Глаз бури", "rarity": "epic", "value": 7000, "chance": 13},
            {"name": "Нектар богов", "rarity": "legendary", "value": 15000, "chance": 8},
            {"name": "Мифический грааль", "rarity": "mythic", "value": 50000, "chance": 4},
        ]
    },
    "mythic": {
        "name": "🌟 Мифический кейс",
        "price": 5000,
        "items": [
            {"name": "Осколок вселенной", "rarity": "epic", "value": 3000, "chance": 30},
            {"name": "Звёздная пыль", "rarity": "epic", "value": 5000, "chance": 25},
            {"name": "Кристалл времени", "rarity": "legendary", "value": 10000, "chance": 20},
            {"name": "Эссенция хаоса", "rarity": "legendary", "value": 20000, "chance": 13},
            {"name": "Сфера судьбы", "rarity": "mythic", "value": 50000, "chance": 8},
            {"name": "Перчатка создателя", "rarity": "mythic", "value": 150000, "chance": 4},
        ]
    },
}

RARITY_EMOJI = {
    "common": "⚪",
    "uncommon": "🟢",
    "rare": "🔵",
    "epic": "🟣",
    "legendary": "🟡",
    "mythic": "🔴",
}


def open_case(case_key):
    """Открывает кейс и возвращает выпавший предмет."""
    case = CASES.get(case_key)
    if not case:
        return None

    multiplier = get_luck_multiplier()
    items = case["items"]

    # Модифицируем шансы: увеличиваем шанс редких предметов при ивенте удачи
    weights = []
    for item in items:
        base = item["chance"]
        if multiplier > 1.0:
            # Чем реже предмет, тем больше буст
            rarity_boost = {"common": 1.0, "uncommon": 1.2, "rare": 1.5, "epic": 2.0, "legendary": 3.0, "mythic": 5.0}
            boost = rarity_boost.get(item["rarity"], 1.0)
            weight = base * (1 + (multiplier - 1) * boost)
        else:
            weight = base
        weights.append(weight)

    chosen = random.choices(items, weights=weights, k=1)[0]

    # Применяем множитель к стоимости
    final_value = int(chosen["value"] * multiplier)

    return {
        "name": chosen["name"],
        "rarity": chosen["rarity"],
        "value": final_value,
        "emoji": RARITY_EMOJI.get(chosen["rarity"], "⚪"),
    }


def get_case_list():
    """Возвращает список кейсов для отображения."""
    result = []
    for key, case in CASES.items():
        result.append({
            "key": key,
            "name": case["name"],
            "price": case["price"],
        })
    return result
