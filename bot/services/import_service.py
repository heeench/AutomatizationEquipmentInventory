import os
import tempfile
import asyncio

from aiogram import types
from aiogram.fsm.context import FSMContext

from db.session import SessionLocal
from excel.importer import ExcelImporter
from bot.handlers import menu
from bot.states.import_states import ImportStates


CANCEL_TEXT = "❌ Отменить операцию"


def cancel_kb():
    return types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text=CANCEL_TEXT)]],
        resize_keyboard=True,
        one_time_keyboard=True
    )


async def start_import(message: types.Message, state: FSMContext):
    """
    Обработчик кнопки "📥 Импорт начальных данных".
    """
    await state.set_state(ImportStates.waiting_for_file)
    await message.answer(
        "📥 Отправьте Excel-файл (.xlsx), сформированный через «📤 Выгрузка в Excel».\n\n"
        "Импорт выполнит:\n"
        "• добавление новых картриджей/складов\n"
        "• добавление новых приходов по датам (IN/INIT) и расходов (OUT)\n"
        "• обновление остатков происходит через добавление операций (данные не удаляются)\n\n"
        "Если передумали — нажмите «❌ Отменить операцию».",
        reply_markup=cancel_kb()
    )


async def process_import_file(message: types.Message, state: FSMContext):
    """
    Принимаем документ, скачиваем, прогоняем ExcelImporter.
    """
    # отмена
    if (message.text or "").strip() == CANCEL_TEXT:
        await state.clear()
        await message.answer("🚫 Импорт отменён.", reply_markup=types.ReplyKeyboardRemove())
        await message.answer("Выберите действие:", reply_markup=menu.main_menu_keyboard())
        return

    doc = message.document
    if not doc:
        await message.answer("Пришлите файл Excel (.xlsx) документом.", reply_markup=cancel_kb())
        return

    filename = (doc.file_name or "").lower()
    if not filename.endswith(".xlsx"):
        await message.answer("Нужен файл формата .xlsx. Пришлите правильный файл.", reply_markup=cancel_kb())
        return

    await message.answer("⏳ Скачиваю файл и выполняю импорт...")

    bot = message.bot
    file = await bot.get_file(doc.file_id)

    # сохраняем во временный файл
    tmp_dir = tempfile.mkdtemp(prefix="cartridge_import_")
    local_path = os.path.join(tmp_dir, doc.file_name or "import.xlsx")
    await bot.download_file(file.file_path, destination=local_path)

    def run_import():
        session = SessionLocal()
        try:
            importer = ExcelImporter(path=local_path, session=session)

            # 1) справочники (upsert за счёт проверок в импортере)
            importer.import_cartridges()
            importer.import_warehouses()

            # 2) склады: ваш универсальный метод, который:
            # - шаблон -> IN по датам (+ опционально INIT из Остатка)
            # - legacy с датами -> IN по датам
            # - 2 колонки -> INIT
            importer.import_stock_template(import_init_from_balance=False)

            # 3) расходы (OUT)
            importer.import_expenses()

            # если хотите, можно вернуть статистику из importer (ниже покажу как улучшить)
            return True, None
        except Exception as e:
            session.rollback()
            return False, str(e)
        finally:
            session.close()

    ok, err = await asyncio.to_thread(run_import)

    # подчистим файл (не критично, но приятно)
    try:
        os.remove(local_path)
    except Exception:
        pass

    await state.clear()

    if not ok:
        await message.answer(
            "❌ Импорт завершился ошибкой.\n\n"
            f"<code>{err}</code>",
            reply_markup=types.ReplyKeyboardRemove()
        )
        await message.answer("Выберите действие:", reply_markup=menu.main_menu_keyboard())
        return

    await message.answer("✅ Импорт выполнен.", reply_markup=types.ReplyKeyboardRemove())
    await message.answer("Выберите действие:", reply_markup=menu.main_menu_keyboard())
