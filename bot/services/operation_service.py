import asyncio
import re
from aiogram import types
from aiogram.fsm.context import FSMContext
from sqlalchemy import func

from bot.handlers import menu
from bot.states.operation_states import OperationStates
from db.session import SessionLocal
from db.models import Cartridge, Warehouse, Operation, OperationType, InstallAddress

# ===================== Нормализация =====================

def normalize(name: str) -> str:
    name = " ".join(name.strip().split())
    name = re.sub(r"([A-Za-z]{2,})(\d+)", r"\1 \2", name)
    return name.upper()

def normalize_cmp(name: str) -> str:
    return re.sub(r"\s+", "", name).upper()

# ===================== UI =====================

def cancel_kb():
    return types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text="❌ Отменить операцию")]],
        resize_keyboard=True,
        one_time_keyboard=True
    )

def cartridge_suggestions_kb(items: list[Cartridge]):
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text=c.model, callback_data=f"cartridge:{c.id}")]
            for c in items
        ]
    )

def warehouses_kb(items: list[Warehouse]):
    return types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text=w.name, callback_data=f"warehouse:{w.id}")]
            for w in items
        ]
    )

def get_names(session, cartridge_id=None, warehouse_id=None):
    cartridge_name = None
    warehouse_name = None

    if cartridge_id:
        c = session.query(Cartridge).get(cartridge_id)
        cartridge_name = c.model if c else "—"

    if warehouse_id:
        w = session.query(Warehouse).get(warehouse_id)
        warehouse_name = w.name if w else "—"

    return cartridge_name, warehouse_name


def format_operation_result(
    op_type,
    cartridge,
    warehouse=None,
    from_wh=None,
    to_wh=None,
    qty=0,
    comment="",
    balance=None
):
    type_map = {
        "IN": "⬆️ Приход",
        "OUT": "⬇️ Расход",
        "WRITE_OFF": "❌ Списание",
        "TRANSFER": "🚚 Перемещение"
    }

    text = f"<b>{type_map.get(op_type, op_type)}</b>\n\n"
    text += f"🖨 Картридж: <b>{cartridge}</b>\n"

    if op_type == "TRANSFER":
        text += f"📦 Откуда: <b>{from_wh}</b>\n"
        text += f"📦 Куда: <b>{to_wh}</b>\n"
    else:
        text += f"📦 Склад: <b>{warehouse}</b>\n"

    text += f"🔢 Количество: <b>{qty}</b>\n"
    text += f"💬 Комментарий: {comment or '—'}\n"

    if balance is not None:
        text += f"\n📊 Остаток: <b>{balance}</b>"

    return text
# ===================== Баланс =====================
def get_balance(session, cartridge_id, warehouse_id=None):
    query = session.query(Operation).filter(Operation.cartridge_id == cartridge_id)

    if warehouse_id is not None:
        query = query.filter(Operation.warehouse_id == warehouse_id)

    balance = 0

    for op in query.all():
        if op.operation_type in (OperationType.IN, OperationType.INIT):
            balance += op.quantity

        elif op.operation_type in (OperationType.OUT, OperationType.WRITE_OFF):
            balance -= op.quantity

    return balance


# ===================== Старт операции =====================

async def start_operation(message: types.Message, state: FSMContext, button_text: str):
    mapping = {
        "⬆️ Приход": "IN",
        "⬇️ Расход": "OUT",
        "❌ Списание": "WRITE_OFF",
        "↩️ Возврат": "IN",
        "🚚 Перемещение": "TRANSFER",
    }

    op_type = mapping.get(button_text)
    if not op_type:
        await message.answer("Неизвестный тип операции.")
        return

    await state.set_state(OperationStates.waiting_for_cartridge)
    await state.update_data(operation_type=op_type)

    await message.answer("Введите модель картриджа:", reply_markup=cancel_kb())

# ===================== Выбор картриджа =====================

async def process_cartridge(message: types.Message, state: FSMContext):
    if message.text == "❌ Отменить операцию":
        await state.clear()
        await message.answer("🚫 Операция отменена.", reply_markup=types.ReplyKeyboardRemove())
        return

    cmp = normalize_cmp(message.text)

    def db():
        s = SessionLocal()
        try:
            exact = s.query(Cartridge).filter(
                func.replace(func.upper(Cartridge.model), " ", "") == cmp
            ).first()

            if exact:
                return exact, None

            suggest = s.query(Cartridge).filter(
                func.replace(func.upper(Cartridge.model), " ", "").like(f"%{cmp}%")
            ).limit(30).all()

            return None, suggest
        finally:
            s.close()

    exact, suggest = await asyncio.to_thread(db)

    if exact:
        await state.update_data(cartridge_id=exact.id)
        await message.answer(f"✅ Выбран картридж: <b>{exact.model}</b>")

        data = await state.get_data()
        if data["operation_type"] == "TRANSFER":
            await ask_transfer_from_warehouse(message, state)
        else:
            await ask_place(message, state)
        return

    if suggest:
        await message.answer("🔍 Найдены похожие:", reply_markup=cartridge_suggestions_kb(suggest))
        return

    await message.answer("❌ Картридж не найден.")
    await state.clear()

async def select_cartridge(callback: types.CallbackQuery, state: FSMContext):
    cartridge_id = int(callback.data.split(":")[1])
    await state.update_data(cartridge_id=cartridge_id)

    def db():
        s = SessionLocal()
        try:
            return s.query(Cartridge).get(cartridge_id)
        finally:
            s.close()

    cartridge = await asyncio.to_thread(db)
    await callback.message.answer(f"✅ Выбран картридж: <b>{cartridge.model}</b>")

    data = await state.get_data()
    if data["operation_type"] == "TRANSFER":
        await ask_transfer_from_warehouse(callback.message, state)
    else:
        await ask_place(callback.message, state)

# ===================== Склады =====================

async def ask_place(message: types.Message, state: FSMContext):
    def db():
        s = SessionLocal()
        try:
            return s.query(Warehouse).all()
        finally:
            s.close()

    warehouses = await asyncio.to_thread(db)

    await state.set_state(OperationStates.waiting_for_place)
    await message.answer("Выберите склад:", reply_markup=warehouses_kb(warehouses))

async def ask_transfer_from_warehouse(message: types.Message, state: FSMContext):
    def db():
        s = SessionLocal()
        try:
            return s.query(Warehouse).all()
        finally:
            s.close()

    warehouses = await asyncio.to_thread(db)

    await state.set_state(OperationStates.waiting_for_from_warehouse)
    await message.answer("Выберите склад-источник:", reply_markup=warehouses_kb(warehouses))

async def select_from_warehouse(callback: types.CallbackQuery, state: FSMContext):
    from_id = int(callback.data.split(":")[1])
    await state.update_data(from_warehouse_id=from_id)

    # 👉 сразу спрашиваем склад-получатель
    def db():
        s = SessionLocal()
        try:
            return s.query(Warehouse).all()
        finally:
            s.close()

    warehouses = await asyncio.to_thread(db)

    await state.set_state(OperationStates.waiting_for_place)

    await callback.message.answer(
        "Выберите склад-получателя:",
        reply_markup=warehouses_kb(warehouses)
    )


async def select_warehouse(callback: types.CallbackQuery, state: FSMContext):
    warehouse_id = int(callback.data.split(":")[1])
    data = await state.get_data()

    if data["operation_type"] == "TRANSFER" and "from_warehouse_id" in data:
        await state.update_data(to_warehouse_id=warehouse_id)
    else:
        await state.update_data(warehouse_id=warehouse_id)

    await state.set_state(OperationStates.waiting_for_quantity)
    await callback.message.answer("Введите количество:", reply_markup=cancel_kb())

# ===================== Количество =====================

async def process_quantity(message: types.Message, state: FSMContext):
    try:
        qty = int(message.text)
        assert qty > 0
    except:
        await message.answer("Введите положительное число.")
        return

    await state.update_data(quantity=qty)
    await state.set_state(OperationStates.waiting_for_comment)
    await message.answer("Введите комментарий:", reply_markup=cancel_kb())

# ===================== Комментарий (финал) =====================

async def process_comment(message: types.Message, state: FSMContext):
    data = await state.get_data()

    if data["operation_type"] == "TRANSFER":
        await save_transfer(message, state, data)
    else:
        await save_operation(message, state, data)

# ===================== Сохранение =====================

async def save_operation(message, state, data):
    cartridge_id = data["cartridge_id"]
    warehouse_id = data.get("warehouse_id")
    quantity = data["quantity"]
    op_type = data["operation_type"]
    comment = message.text.strip()
    user = message.from_user

    def db():
        s = SessionLocal()
        try:
            if op_type == "OUT" and quantity > get_balance(s, cartridge_id):
                return False, get_balance(s, cartridge_id), None

            op = Operation(
                cartridge_id=cartridge_id,
                warehouse_id=warehouse_id,
                quantity=quantity,
                operation_type=op_type,
                comment=comment,
                user_id=user.id,
                user_name=user.username
            )
            s.add(op)
            s.commit()

            balance = get_balance(s, cartridge_id)
            cartridge_name, warehouse_name = get_names(
                s, cartridge_id, warehouse_id
            )

            return True, balance, (cartridge_name, warehouse_name)
        finally:
            s.close()

    ok, balance, names = await asyncio.to_thread(db)

    if not ok:
        await message.answer(f"❌ Недостаточно. Доступно: {balance}")
        return

    cartridge_name, warehouse_name = names

    result_text = format_operation_result(
        op_type,
        cartridge=cartridge_name,
        warehouse=warehouse_name,
        qty=quantity,
        comment=comment,
        balance=balance
    )

    await state.clear()
    await message.answer(result_text)
    await message.answer("Выберите действие:", reply_markup=menu.main_menu_keyboard())

async def save_transfer(message, state, data):
    cartridge_id = data["cartridge_id"]
    qty = data["quantity"]
    from_id = data["from_warehouse_id"]
    to_id = data["to_warehouse_id"]
    comment = message.text.strip()
    user = message.from_user

    def db():
        s = SessionLocal()
        try:
            source_balance = get_balance(s, cartridge_id, warehouse_id=from_id)

            if qty > source_balance:
                return False, source_balance, None

            out_op = Operation(
                cartridge_id=cartridge_id,
                warehouse_id=from_id,
                quantity=qty,
                operation_type=OperationType.OUT,
                comment=f"Перемещение: {comment}",
                user_id=user.id,
                user_name=user.username
            )

            in_op = Operation(
                cartridge_id=cartridge_id,
                warehouse_id=to_id,
                quantity=qty,
                operation_type=OperationType.IN,
                comment=f"Перемещение: {comment}",
                user_id=user.id,
                user_name=user.username
            )

            s.add_all([out_op, in_op])
            s.commit()

            new_source_balance = get_balance(s, cartridge_id, warehouse_id=from_id)
            new_target_balance = get_balance(s, cartridge_id, warehouse_id=to_id)

            return True, new_source_balance, new_target_balance

        finally:
            s.close()

    ok, source_balance, target_balance = await asyncio.to_thread(db)

    if not ok:
        await message.answer(f"❌ Недостаточно на складе-источнике. Доступно: {source_balance}")
        return

    await state.clear()

    await message.answer(
        f"✅ Перемещение выполнено\n\n"
        f"📦 Со склада: остаток {source_balance}\n"
        f"📥 На складе-получателе: остаток {target_balance}"
    )

    await message.answer("Выберите действие:", reply_markup=menu.main_menu_keyboard())


