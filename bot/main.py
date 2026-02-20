import asyncio
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart

from bot.services import operation_service
from bot.states.operation_states import OperationStates
from bot.config import BOT_TOKEN
from bot.handlers import menu
from bot.services import cartridge_service
from bot.states.cartridge_states import AddCartridge
from bot.services import import_service
from bot.states.import_states import ImportStates


async def main():
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode="HTML")
    )

    dp = Dispatcher()

    # --- Команда /start ---
    dp.message.register(menu.cmd_start, CommandStart())

    dp.message.register(import_service.process_import_file, ImportStates.waiting_for_file)

    # --- FSM: добавление картриджа ---
    dp.message.register(
        cartridge_service.process_cartridge_name,
        AddCartridge.waiting_for_name
    )

    # --- callback: выбор подсказки картриджа ---
    dp.callback_query.register(
        cartridge_service.process_cartridge_callback,
        F.data.startswith("use_") | F.data.startswith("force_add_")
    )

    # --- FSM: добавление картриджа ---
    dp.message.register(
        operation_service.process_cartridge,
        OperationStates.waiting_for_cartridge
    )

    dp.message.register(
        operation_service.process_comment,
        OperationStates.waiting_for_comment
    )

    # --- callback: выбор картриджа из suggestions ---
    dp.callback_query.register(
        operation_service.select_cartridge,
        F.data.startswith("cartridge:"),
        OperationStates.waiting_for_cartridge
    )

    # --- callback: выбор склада ---
    dp.callback_query.register(
        operation_service.select_warehouse,
        F.data.startswith("warehouse:"),
        OperationStates.waiting_for_place
    )

    # callback: выбор склада-источника
    dp.callback_query.register(
        operation_service.select_from_warehouse,
        F.data.startswith("warehouse:"),
        OperationStates.waiting_for_from_warehouse
    )

    # --- ввод количества ---
    dp.message.register(
        operation_service.process_quantity,
        OperationStates.waiting_for_quantity
    )

    dp.callback_query.register(
        cartridge_service.select_printer_callback,
        F.data.startswith("printer:")
    )

    # --- Главное меню ---
    from bot.services.operation_service import CANCEL_TEXT

    dp.message.register(menu.handle_menu, F.text & (F.text != CANCEL_TEXT))

    # 🚀 Запуск бота
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
