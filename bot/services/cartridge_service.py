import asyncio
from aiogram import types
from aiogram.fsm.context import FSMContext
from sqlalchemy import func

from db.session import SessionLocal
from db.models import Cartridge, CartridgePrinter
from bot.states.cartridge_states import (
    AddCartridge,
    RenameCartridge,
    DeleteCartridge,
    CartridgePrinters,
)
from bot.keyboards import cartridges_menu_keyboard

# 1️⃣ Показ списка картриджей
async def show_cartridges_list(message: types.Message):
    def build():
        session = SessionLocal()
        try:
            cartridges = session.query(Cartridge).order_by(Cartridge.model).all()
            if not cartridges:
                return "Пока нет картриджей."

            lines = ["📃 Список картриджей:"]
            for c in cartridges:
                lines.append(f"• {c.model}")

            return "\n".join(lines)
        finally:
            session.close()

    text = await asyncio.to_thread(build)
    await message.answer(text, reply_markup=cartridges_menu_keyboard())


# 2️⃣ Начало добавления
async def start_add_cartridge(message: types.Message, state: FSMContext):
    await state.set_state(AddCartridge.waiting_for_name)
    await message.answer(
        "Введите название картриджа.\n"
        "Я покажу подсказки из существующих моделей:"
    )
# Кнопки подсказок
from aiogram import types

def build_suggestions_keyboard(suggestions: list[str], new_model: str) -> types.InlineKeyboardMarkup:
    # каждая подсказка — отдельный ряд
    inline_kb = [[types.InlineKeyboardButton(text=model, callback_data=f"use_{model}")]
                 for model in suggestions]

    # последняя кнопка — отдельный ряд
    inline_kb.append([
        types.InlineKeyboardButton(
            text=f"✅ Добавить {new_model}",
            callback_data=f"force_add_{new_model}"
        )
    ])

    kb = types.InlineKeyboardMarkup(inline_keyboard=inline_kb)
    return kb

# Обработка текста при вводе
async def process_cartridge_name(message: types.Message, state: FSMContext):
    user_input = (message.text or "").strip()
    if not user_input:
        return

    def db_logic():
        session = SessionLocal()
        try:
            clean_input = user_input.lower().strip()

            # Проверяем точное совпадение
            exact = session.query(Cartridge).filter(
                func.lower(func.trim(Cartridge.model)) == clean_input
            ).first()
            if exact:
                return "exists", exact.model, []

            # Ищем подсказки
            suggestions = session.query(Cartridge).filter(
                func.lower(func.trim(Cartridge.model)).like(f"%{clean_input}%")
            ).order_by(Cartridge.model).all()
            suggestion_models = [c.model for c in suggestions]

            # Если ничего не нашли
            if not suggestions:
                return "new", user_input, []

            return "suggest", user_input, suggestion_models
        finally:
            session.close()

    result, payload, suggestions = await asyncio.to_thread(db_logic)

    if result == "exists":
        await message.answer(f"✅ Картридж **{payload}** уже существует.")
        await state.clear()
        await message.answer("Меню картриджей:", reply_markup=cartridges_menu_keyboard())


    elif result == "suggest":
        await message.answer(
            f"🔎 Найдены похожие модели на '{payload}':",
            reply_markup=build_suggestions_keyboard(suggestions, payload)
        )

    else:
        # Создаём новый, если подсказок нет
        session = SessionLocal()
        try:
            new = Cartridge(model=payload)
            session.add(new)
            session.commit()
        finally:
            session.close()

        await message.answer(f"➕ Картридж **{payload}** успешно добавлен.")
        await state.clear()
        await message.answer("Меню картриджей:", reply_markup=cartridges_menu_keyboard())


async def process_cartridge_callback(callback: types.CallbackQuery, state: FSMContext):
    data = callback.data

    if data.startswith("use_"):
        model_name = data.replace("use_", "")

    elif data.startswith("force_add_"):
        model_name = data.replace("force_add_", "")

    else:
        await callback.answer("Неизвестное действие")
        return

    session = SessionLocal()
    try:
        existing = session.query(Cartridge).filter(Cartridge.model == model_name).first()

        if existing:
            text = f"✅ Картридж **{model_name}** уже существует."
        else:
            new = Cartridge(model=model_name)
            session.add(new)
            session.commit()
            text = f"➕ Картридж **{model_name}** успешно добавлен."
    finally:
        session.close()

    await state.clear()
    await callback.message.answer(text, reply_markup=cartridges_menu_keyboard())
    await callback.answer()


# 3️⃣ Переименование и удаление

async def start_rename_cartridge(message: types.Message, state: FSMContext):
    await state.set_state(RenameCartridge.waiting_for_old)
    await message.answer(
        "Введите текущее название картриджа, который хотите переименовать:"
    )


async def process_rename_old(message: types.Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name:
        await message.answer("Название не может быть пустым, введите ещё раз:")
        return

    session = SessionLocal()
    try:
        cart = (
            session.query(Cartridge)
            .filter(func.lower(func.trim(Cartridge.model)) == name.lower().strip())
            .first()
        )
        if not cart:
            await message.answer("Такой картридж не найден, попробуйте ещё раз:")
            return

        await state.update_data(rename_id=cart.id)
    finally:
        session.close()

    await state.set_state(RenameCartridge.waiting_for_new)
    await message.answer(
        f"Введите новое название для картриджа:"
    )


async def process_rename_new(message: types.Message, state: FSMContext):
    new_name = (message.text or "").strip()
    if not new_name:
        await message.answer("Новое название не может быть пустым, введите ещё раз:")
        return

    data = await state.get_data()
    cart_id = data.get("rename_id")
    if not cart_id:
        await message.answer("Не удалось определить, какой картридж переименовать.")
        await state.clear()
        return

    session = SessionLocal()
    try:
        # Проверяем, что такого имени ещё нет
        exists = session.query(Cartridge).filter_by(model=new_name).first()
        if exists:
            await message.answer("Картридж с таким названием уже существует, введите другое имя:")
            return

        cart = session.query(Cartridge).get(cart_id)
        if not cart:
            await message.answer("Картридж не найден, операция отменена.")
            await state.clear()
            return

        old_name = cart.model
        cart.model = new_name
        session.commit()
    finally:
        session.close()

    await state.clear()
    await message.answer(
        f"✅ Картридж «{old_name}» переименован в «{new_name}».",
        reply_markup=cartridges_menu_keyboard(),
    )


async def start_delete_cartridge(message: types.Message, state: FSMContext):
    await state.set_state(DeleteCartridge.waiting_for_model)
    await message.answer(
        "Введите точное название картриджа, который хотите удалить.\n"
        "⚠️ Картридж с существующими операциями удалить нельзя."
    )


async def process_delete_cartridge(message: types.Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name:
        await message.answer("Название не может быть пустым, введите ещё раз:")
        return

    from db.models import Operation  # локальный импорт, чтобы избежать циклов

    session = SessionLocal()
    try:
        cart = (
            session.query(Cartridge)
            .filter(func.lower(func.trim(Cartridge.model)) == name.lower().strip())
            .first()
        )
        if not cart:
            await message.answer("Такой картридж не найден, попробуйте ещё раз:")
            return

        has_ops = session.query(Operation).filter_by(cartridge_id=cart.id).first()
        if has_ops:
            await message.answer(
                "❌ Нельзя удалить картридж, по которому уже есть операции в базе."
            )
            await state.clear()
            await message.answer("Меню картриджей:", reply_markup=cartridges_menu_keyboard())
            return

        session.delete(cart)
        session.commit()
    finally:
        session.close()

    await state.clear()
    await message.answer(
        f"🗑 Картридж «{name}» удалён.",
        reply_markup=cartridges_menu_keyboard(),
    )

def build_printer_suggestions_keyboard(printers: list[str]) -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(
                text=p,
                callback_data=f"printer:{p}"
            )]
            for p in printers
        ]
    )


async def start_printers_for_cartridge(message: types.Message, state: FSMContext):
    await state.set_state(CartridgePrinters.waiting_for_model)
    await message.answer(
        "Введите модель принтера, чтобы узнать подходящие картриджи:"
    )

async def process_printers_model(message: types.Message, state: FSMContext):
    user_input = (message.text or "").strip()
    if not user_input:
        return

    session = SessionLocal()
    try:
        clean = user_input.lower()

        # 1️⃣ точное совпадение
        exact = (
            session.query(CartridgePrinter.printer_model)
            .filter(func.lower(CartridgePrinter.printer_model) == clean)
            .distinct()
            .first()
        )

        if exact:
            await show_cartridges_for_printer(message, exact[0])
            await state.clear()
            return

        # 2️⃣ подсказки
        suggestions = (
            session.query(CartridgePrinter.printer_model)
            .filter(
                func.lower(CartridgePrinter.printer_model)
                .like(f"%{clean}%")
            )
            .distinct()
            .order_by(CartridgePrinter.printer_model)
            .limit(20)
            .all()
        )

        printers = [p[0] for p in suggestions]

        if printers:
            await message.answer(
                f"🔎 Найдены похожие принтеры на **{user_input}**:",
                reply_markup=build_printer_suggestions_keyboard(printers)
            )
            return

        await message.answer(
            f"❌ Принтер **{user_input}** не найден в базе."
        )

    finally:
        session.close()

async def select_printer_callback(callback: types.CallbackQuery, state: FSMContext):
    printer = callback.data.replace("printer:", "")
    await callback.answer()

    await show_cartridges_for_printer(callback.message, printer)
    await state.clear()

async def show_cartridges_for_printer(message: types.Message, printer: str):
    session = SessionLocal()
    try:
        cartridges = (
            session.query(Cartridge)
            .join(CartridgePrinter)
            .filter(CartridgePrinter.printer_model == printer)
            .order_by(Cartridge.model)
            .all()
        )

        if not cartridges:
            await message.answer(
                f"❌ Для принтера **{printer}** нет связанных картриджей."
            )
            return

        lines = [f"🖨 Принтер: **{printer}**", "📦 Подходящие картриджи:"]
        lines += [f"• {c.model}" for c in cartridges]

        await message.answer("\n".join(lines))

    finally:
        session.close()

    await message.answer(
        "Меню картриджей:",
        reply_markup=cartridges_menu_keyboard()
    )
