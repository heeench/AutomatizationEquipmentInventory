# bot/menu.py
from aiogram import types
from aiogram.fsm.context import FSMContext

from bot.config import is_admin
from bot.keyboards import (
    main_menu_keyboard,
    cartridges_menu_keyboard,
    operations_menu_keyboard,
    reports_menu_keyboard,
)
from bot.services import (
    cartridge_service,
    operation_service,
    report_service,
    import_service,
)
from bot.states.cartridge_states import (
    AddCartridge,
    RenameCartridge,
    DeleteCartridge,
    CartridgePrinters,
)
from bot.states.operation_states import OperationStates

async def cmd_start(message: types.Message):
    user_id = message.from_user.id if message.from_user else None
    user_name = message.from_user.username if message.from_user else None

    if not user_id or not is_admin(user_id):
        await message.answer("⛔ У вас нет доступа к боту.")
        return

    # если username пустой, сделаем запасной вариант
    display_name = user_name or (message.from_user.first_name if message.from_user else None) or "друг"

    await message.answer(
        f"Привет, {display_name}! Выберите действие:",
        reply_markup=main_menu_keyboard()
    )


async def handle_menu(message: types.Message, state: FSMContext):
    text = (message.text or "").strip()

    current_state = await state.get_state()

    # ================== Глобальная обработка "Назад" ==================
    if text in ("🔙 В главное меню", "⬅️ Назад", "🔙 Назад к отчётам"):
        # Очищаем любое текущее состояние FSM (добавление картриджа, операция и т.п.)
        await state.clear()

        if text == "🔙 Назад к отчётам":
            await message.answer(
                "Меню отчётов:",
                reply_markup=reports_menu_keyboard()
            )
            return

        # Для "🔙 В главное меню" и "⬅️ Назад" возвращаем в главное меню
        await message.answer(
            "Главное меню:",
            reply_markup=main_menu_keyboard()
        )
        return

    # Если нажата любая "менюшная" кнопка – прерываем текущее состояние ввода (FSM)
    # и начинаем новую ветку диалога.
    MENU_BUTTONS = {
        "📦 Справочник картриджей",
        "📋 Список картриджей",
        "➕ Добавить картридж",
        "✏️ Переименовать",
        "🗑 Удалить картридж",
        "🖨 Совместимость принтеров",
        "🧾 Операции",
        "⬆️ Приход",
        "⬇️ Расход",
        "❌ Списание",
        "↩️ Возврат",
        "🚚 Перемещение",
        "📊 Отчёты",
        "📦 Общие остатки",
        "📦 Остатки по складам",
        "📉 Отчёт по расходам",
        "📜 История операций",
        "📤 Выгрузка в Excel",
        "📥 Импорт начальных данных",
    }
    if text in MENU_BUTTONS and current_state is not None:
        await state.clear()
        current_state = None

    # Если мы в состоянии добавления/редактирования картриджа — передаём в соответствующие обработчики FSM
    if current_state == AddCartridge.waiting_for_name.state:
        await cartridge_service.process_cartridge_name(message, state)
        return

    if current_state == RenameCartridge.waiting_for_old.state:
        await cartridge_service.process_rename_old(message, state)
        return

    if current_state == RenameCartridge.waiting_for_new.state:
        await cartridge_service.process_rename_new(message, state)
        return

    if current_state == DeleteCartridge.waiting_for_model.state:
        await cartridge_service.process_delete_cartridge(message, state)
        return

    if current_state == CartridgePrinters.waiting_for_model.state:
        await cartridge_service.process_printers_model(message, state)
        return

    if current_state == CartridgePrinters.waiting_for_printers.state:
        await cartridge_service.process_printers_update(message, state)
        return

    # FSM: операции (последовательный ввод)
    if current_state == OperationStates.waiting_for_cartridge.state:
        await operation_service.process_cartridge(message, state)
        return

    if current_state == OperationStates.waiting_for_place.state:
        await operation_service.process_comment(message, state)
        return

    if current_state == OperationStates.waiting_for_quantity.state:
        await operation_service.process_quantity(message, state)
        return


    # ================== Справочник картриджей ==================
    if text == "📦 Справочник картриджей":
        await message.answer(
            "Меню картриджей:",
            reply_markup=cartridges_menu_keyboard()
        )
        return

    if text == "📋 Список картриджей":
        await cartridge_service.show_cartridges_list(message)
        return

    if text == "➕ Добавить картридж":
        await cartridge_service.start_add_cartridge(message, state)
        return

    if text == "✏️ Переименовать":
        await cartridge_service.start_rename_cartridge(message, state)
        return

    if text == "🗑 Удалить картридж":
        await cartridge_service.start_delete_cartridge(message, state)
        return

    if text == "🖨 Совместимость принтеров":
        await cartridge_service.start_printers_for_cartridge(message, state)
        return

    # ... остальной код меню ...


    # ================== Операции ==================
    if text == "🧾 Операции":
        await message.answer(
            "Меню операций:",
            reply_markup=operations_menu_keyboard()
        )
        return

    if text in ("⬆️ Приход", "⬇️ Расход", "❌ Списание", "↩️ Возврат", "🚚 Перемещение"):
        await operation_service.start_operation(message, state, text)
        return

    # ================== Отчёты ==================
    if text == "📊 Отчёты":
        await message.answer(
            "Меню отчётов:",
            reply_markup=reports_menu_keyboard()
        )
        return

    if text == "📦 Общие остатки":
        await report_service.total_stock(message)
        return

    if text == "📦 Остатки по складам":
        await report_service.choose_warehouse(message)
        return

    if text.startswith("🏬 "):
        await report_service.stock_by_warehouse(
            message,
            text.replace("🏬 ", "", 1)
        )
        return

    if text == "📉 Отчёт по расходам":
        await report_service.choose_warehouse_for_expenses(message)
        return

    if text.startswith("🏥 "):
        await report_service.expenses_by_warehouse(
            message,
            text.replace("🏥 ", "", 1)
        )
        return

    if text == "📜 История операций":
        await report_service.history(message)
        return

    if text == "📤 Выгрузка в Excel":
        await report_service.export_excel(message)
        return

    # ================== Импорт ==================
    if message.text == "📥 Импорт начальных данных":
        await import_service.start_import(message, state)  # state должен быть в сигнатуре handle_menu
        return

    # ================== Fallback ==================
    await message.answer(
        "Не понял команду. Используйте кнопки меню.",
        reply_markup=main_menu_keyboard()
    )
