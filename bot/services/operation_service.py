# operation_service.py
import asyncio
import re
from aiogram import types
from aiogram.fsm.context import FSMContext
from sqlalchemy import func

from bot.handlers import menu
from bot.keyboards import main_menu_keyboard
from bot.states.operation_states import OperationStates
from db.session import SessionLocal
from db.models import Cartridge, Warehouse, Operation, OperationType

# ===================== Нормализация =====================

def normalize(name: str) -> str:
    name = " ".join((name or "").strip().split())
    name = re.sub(r"([A-Za-z]{2,})(\d+)", r"\1 \2", name)
    return name.upper()

def normalize_cmp(name: str) -> str:
    return re.sub(r"\s+", "", (name or "")).upper()

# ===================== UI =====================

CANCEL_TEXT = "❌ Отменить операцию"

def cancel_kb():
    return types.ReplyKeyboardMarkup(
        keyboard=[[types.KeyboardButton(text=CANCEL_TEXT)]],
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

def _get_names(session, cartridge_id=None, warehouse_id=None):
    cartridge_name = "—"
    warehouse_name = "—"

    if cartridge_id:
        c = session.get(Cartridge, cartridge_id)
        cartridge_name = c.model if c else "—"

    if warehouse_id:
        w = session.get(Warehouse, warehouse_id)
        warehouse_name = w.name if w else "—"

    return cartridge_name, warehouse_name

def _op_code(op_type) -> str:
    # Для форматирования/маппинга в тексте
    if isinstance(op_type, OperationType):
        return op_type.name
    return str(op_type)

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
        "TRANSFER": "🚚 Перемещение",
        "INIT": "🆕 Инициализация",
    }

    op_code = _op_code(op_type)

    text = f"<b>{type_map.get(op_code, op_code)}</b>\n\n"
    text += f"🖨 Картридж: <b>{cartridge}</b>\n"

    if op_code == "TRANSFER":
        text += f"📦 Откуда: <b>{from_wh}</b>\n"
        text += f"📦 Куда: <b>{to_wh}</b>\n"
    else:
        text += f"📦 Склад: <b>{warehouse}</b>\n"

    text += f"🔢 Количество: <b>{qty}</b>\n"
    text += f"💬 Комментарий: {comment or '—'}\n"

    if balance is not None:
        text += f"\n📊 Остаток: <b>{balance}</b>"

    return text

# ===================== Общие helpers =====================

async def _try_cancel(message: types.Message, state: FSMContext) -> bool:
    if (message.text or "").strip() == CANCEL_TEXT:
        await state.clear()
        await message.answer("🚫 Операция отменена.", reply_markup=types.ReplyKeyboardRemove())
        await message.answer("Выберите действие:", reply_markup=main_menu_keyboard())
        return True
    return False

def _to_operation_type(code: str) -> OperationType:
    """
    FSM хранит строковые коды: 'IN', 'OUT', 'WRITE_OFF', 'INIT'.
    Преобразуем в OperationType (и ловим ошибки аккуратно).
    """
    try:
        return OperationType[code]
    except Exception:
        # на случай если enum задан как values, а не names
        return OperationType(code)

# ===================== Баланс =====================

def get_balance(session, cartridge_id: int, warehouse_id: int | None = None) -> int:
    query = session.query(Operation).filter(Operation.cartridge_id == cartridge_id)
    if warehouse_id is not None:
        query = query.filter(Operation.warehouse_id == warehouse_id)

    balance = 0
    for op in query.all():
        # op.operation_type может быть и Enum, и строкой (из старых данных)
        op_t = op.operation_type
        if isinstance(op_t, str):
            try:
                op_t = _to_operation_type(op_t)
            except Exception:
                # если совсем мусор — пропускаем, чтобы не ломать бота
                continue

        if op_t in (OperationType.IN, OperationType.INIT):
            balance += op.quantity
        elif op_t in (OperationType.OUT, OperationType.WRITE_OFF):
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
    if await _try_cancel(message, state):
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
            return s.get(Cartridge, cartridge_id)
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

    def db():
        s = SessionLocal()
        try:
            return s.query(Warehouse).all()
        finally:
            s.close()

    warehouses = await asyncio.to_thread(db)

    await state.set_state(OperationStates.waiting_for_place)
    await callback.message.answer("Выберите склад-получателя:", reply_markup=warehouses_kb(warehouses))

async def select_warehouse(callback: types.CallbackQuery, state: FSMContext):
    warehouse_id = int(callback.data.split(":")[1])
    data = await state.get_data()

    if data.get("operation_type") == "TRANSFER" and data.get("from_warehouse_id") is not None:
        # небольшой safeguard: источник и получатель не должны совпадать
        if warehouse_id == data["from_warehouse_id"]:
            await callback.message.answer("❌ Склад-получатель не может совпадать со складом-источником. Выберите другой.")
            return
        await state.update_data(to_warehouse_id=warehouse_id)
    else:
        await state.update_data(warehouse_id=warehouse_id)

    await state.set_state(OperationStates.waiting_for_quantity)
    await callback.message.answer("Введите количество:", reply_markup=cancel_kb())

# ===================== Количество =====================

async def process_quantity(message: types.Message, state: FSMContext):
    if await _try_cancel(message, state):
        return

    try:
        qty = int((message.text or "").strip())
        if qty <= 0:
            raise ValueError
    except Exception:
        await message.answer("Введите положительное число.")
        return

    await state.update_data(quantity=qty)
    await state.set_state(OperationStates.waiting_for_comment)
    await message.answer("Введите комментарий:", reply_markup=cancel_kb())

# ===================== Комментарий (финал) =====================

async def process_comment(message: types.Message, state: FSMContext):
    if await _try_cancel(message, state):
        return

    data = await state.get_data()
    if data["operation_type"] == "TRANSFER":
        await save_transfer(message, state, data)
    else:
        await save_operation(message, state, data)

# ===================== Сохранение =====================

async def save_operation(message: types.Message, state: FSMContext, data: dict):
    cartridge_id = data["cartridge_id"]
    warehouse_id = data.get("warehouse_id")
    quantity = data["quantity"]
    op_code = data["operation_type"]  # 'IN'/'OUT'/'WRITE_OFF'/...
    comment = (message.text or "").strip()
    user = message.from_user

    def db():
        s = SessionLocal()
        try:
            op_type = _to_operation_type(op_code)

            # ✅ КЛЮЧЕВОЕ ИСПРАВЛЕНИЕ:
            # расход/списание проверяем по конкретному складу
            if op_type in (OperationType.OUT, OperationType.WRITE_OFF):
                available = get_balance(s, cartridge_id, warehouse_id=warehouse_id)
                if quantity > available:
                    return False, available, None

            op = Operation(
                cartridge_id=cartridge_id,
                warehouse_id=warehouse_id,
                quantity=quantity,
                operation_type=op_type,   # ✅ всегда Enum в БД
                comment=comment,
                user_id=user.id,
                user_name=user.username
            )
            s.add(op)
            s.commit()

            balance = get_balance(s, cartridge_id, warehouse_id=warehouse_id)
            cartridge_name, warehouse_name = _get_names(s, cartridge_id, warehouse_id)

            return True, balance, (cartridge_name, warehouse_name, op_type)
        finally:
            s.close()

    ok, balance_or_available, payload = await asyncio.to_thread(db)

    if not ok:
        await message.answer(f"❌ Недостаточно. Доступно на складе: {balance_or_available}")
        return

    cartridge_name, warehouse_name, op_type = payload

    result_text = format_operation_result(
        op_type,
        cartridge=cartridge_name,
        warehouse=warehouse_name,
        qty=quantity,
        comment=comment,
        balance=balance_or_available
    )

    await state.clear()
    await message.answer(result_text)
    await message.answer("Выберите действие:", reply_markup=menu.main_menu_keyboard())

async def save_transfer(message: types.Message, state: FSMContext, data: dict):
    cartridge_id = data["cartridge_id"]
    qty = data["quantity"]
    from_id = data["from_warehouse_id"]
    to_id = data["to_warehouse_id"]
    comment = (message.text or "").strip()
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
