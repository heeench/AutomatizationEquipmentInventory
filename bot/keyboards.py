from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

def main_menu_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="📦 Справочник картриджей"),
                KeyboardButton(text="🧾 Операции"),
            ],
            [
                KeyboardButton(text="📊 Отчёты"),
                KeyboardButton(text="📥 Импорт начальных данных"),
            ],
        ],
        resize_keyboard=True
    )


def operations_menu_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="⬆️ Приход"),
                KeyboardButton(text="⬇️ Расход"),
            ],
            [
                KeyboardButton(text="❌ Списание"),
                KeyboardButton(text="↩️ Возврат"),
            ],
            [
                KeyboardButton(text="🚚 Перемещение"),  # <- новая кнопка
            ],
            [
                KeyboardButton(text="🔙 В главное меню"),
            ]
        ],
        resize_keyboard=True
    )

def reports_menu_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📦 Общие остатки")],
            [KeyboardButton(text="📦 Остатки по складам")],
            [KeyboardButton(text="📉 Отчёт по расходам")],
            [KeyboardButton(text="📜 История операций")],
            [KeyboardButton(text="📤 Выгрузка в Excel")],
            [KeyboardButton(text="🔙 В главное меню")],
        ],
        resize_keyboard=True
    )

def cartridges_menu_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ Добавить картридж")],
            [KeyboardButton(text="📋 Список картриджей")],
            [KeyboardButton(text="✏️ Переименовать"), KeyboardButton(text="🗑 Удалить картридж")],
            [KeyboardButton(text="🖨 Совместимость принтеров")],
            [KeyboardButton(text="⬅️ Назад")]
        ],
        resize_keyboard=True
    )


def warehouses_keyboard(warehouses: list[str]) -> ReplyKeyboardMarkup:
    """ Клавиатура выбора склада для отчёта. """
    rows = []
    for name in warehouses:
        rows.append([KeyboardButton(text=f"🏬 {name}")])

    rows.append([KeyboardButton(text="🔙 Назад к отчётам")])

    return ReplyKeyboardMarkup(
        keyboard=rows, resize_keyboard=True, one_time_keyboard=False,
    )

def branches_keyboard(branches: list[str]) -> ReplyKeyboardMarkup:
    """ Клавиатура выбора филиала/поликлиники для отчёта по расходам. """
    rows = []
    for name in branches:
        rows.append([KeyboardButton(text=f"🏥 {name}")])

    rows.append([KeyboardButton(text="🔙 Назад к отчётам")])

    return ReplyKeyboardMarkup(
        keyboard=rows, resize_keyboard=True, one_time_keyboard=False,
    )