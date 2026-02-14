import asyncio
import tempfile
from datetime import datetime

import pandas as pd
from aiogram.types import FSInputFile, Message

from db.session import SessionLocal
from db.models import (
    Operation, Cartridge, Warehouse, InstallAddress, OperationType
)
from bot.utils import format_table, send_long_message
from bot.keyboards import (
    reports_menu_keyboard,
    warehouses_keyboard,
    branches_keyboard,
)

# ---------- ОБЩИЕ ОСТАТКИ ----------
async def total_stock(message: Message):
    def build():
        session = SessionLocal()
        try:
            ops = (
                session.query(Operation, Cartridge.model)
                .join(Cartridge, Operation.cartridge_id == Cartridge.id)
                .all()
            )
            if not ops:
                return "Пока нет данных по остаткам."

            total = {}
            for op, model in ops:
                sign = 1 if op.operation_type in (OperationType.INIT, OperationType.IN) else -1
                total[model] = total.get(model, 0) + sign * op.quantity

            grand_total = sum(q for q in total.values() if q > 0)

            lines = [
                "Итоговые остатки по всем складам (по моделям):",
                f"Всего картриджей (шт.): {grand_total}",
                "",
            ]

            rows = [[m, str(q)] for m, q in sorted(total.items()) if q != 0]
            lines.extend(format_table(["Модель", "Остаток"], rows))
            return "\n".join(lines)
        finally:
            session.close()

    text = await asyncio.to_thread(build)
    await send_long_message(message, text, reply_markup=reports_menu_keyboard())


# ---------- ВЫБОР СКЛАДА ----------
async def choose_warehouse(message: Message):
    def get():
        session = SessionLocal()
        try:
            names = [w.name for w in session.query(Warehouse).order_by(Warehouse.name)]
            return names or ["Без склада"]
        finally:
            session.close()

    warehouses = await asyncio.to_thread(get)
    await message.answer(
        "Выберите склад:",
        reply_markup=warehouses_keyboard(warehouses)
    )


async def stock_by_warehouse(message: Message, warehouse_name: str):
    def build():
        session = SessionLocal()
        try:
            stocks = {}
            ops = (
                session.query(Operation, Cartridge.model, Warehouse.name)
                .join(Cartridge, Operation.cartridge_id == Cartridge.id)
                .outerjoin(Warehouse, Operation.warehouse_id == Warehouse.id)
                .all()
            )

            for op, model, wh in ops:
                wh = wh or "Без склада"
                if wh != warehouse_name:
                    continue
                sign = 1 if op.operation_type in (OperationType.IN, OperationType.INIT) else -1
                stocks[model] = stocks.get(model, 0) + sign * op.quantity

            if not stocks:
                return f"По складу «{warehouse_name}» нет данных."

            rows = [[m, str(q)] for m, q in sorted(stocks.items()) if q != 0]
            lines = [f"Остатки по складу «{warehouse_name}»:", ""]
            lines.extend(format_table(["Модель", "Остаток"], rows))
            return "\n".join(lines)
        finally:
            session.close()

    text = await asyncio.to_thread(build)
    await send_long_message(message, text, reply_markup=reports_menu_keyboard())


# ---------- ВЫБОР ПОЛИКЛИНИКИ ----------
async def choose_warehouse_for_expenses(message: Message):
    def get():
        session = SessionLocal()
        try:
            names = [
                w.name
                for w in session.query(Warehouse)
                .order_by(Warehouse.name)
                .all()
            ]
            return names
        finally:
            session.close()

    warehouses = await asyncio.to_thread(get)

    await message.answer(
        "Выберите склад:",
        reply_markup=warehouses_keyboard(warehouses)
    )

async def expenses_by_warehouse(message: Message, warehouse_name: str):
    def build():
        session = SessionLocal()
        try:
            rows = (
                session.query(
                    Operation,
                    Cartridge.model,
                    Warehouse.name
                )
                .join(Cartridge)
                .join(Warehouse)
                .filter(
                    Operation.operation_type == OperationType.OUT,
                    Warehouse.name == warehouse_name
                )
                .order_by(Operation.created_at.desc())
                .limit(200)
                .all()
            )

            if not rows:
                return f"По складу «{warehouse_name}» нет расходов."

            table = []
            for op, model, wh in rows:
                date = op.created_at.date().strftime("%d.%m.%Y")
                table.append([model, str(op.quantity), date])

            lines = [f"Расходы по складу «{warehouse_name}»:", ""]
            lines.extend(format_table(["Модель", "Кол-во", "Дата"], table))
            return "\n".join(lines)

        finally:
            session.close()

    text = await asyncio.to_thread(build)
    await send_long_message(message, text, reply_markup=reports_menu_keyboard())

# ---------- ИСТОРИЯ ----------
async def history(message: Message):
    OPERATION_LABELS = {
        OperationType.INIT: "инициализация",
        OperationType.IN: "приход",
        OperationType.OUT: "расход",
        OperationType.WRITE_OFF: "списание",
    }

    def build():
        session = SessionLocal()
        try:
            rows = (
                session.query(
                    Operation, Cartridge.model,
                    Warehouse.name, InstallAddress.location,
                )
                .join(Cartridge)
                .outerjoin(Warehouse)
                .outerjoin(InstallAddress)
                .order_by(Operation.created_at.desc())
                .limit(50)
                .all()
            )

            lines = []
            for op, model, wh, addr in rows:
                dt = op.created_at.strftime("%d.%m.%Y %H:%M")
                place = "; ".join(filter(None, [wh, addr])) or "не указано"
                lines.append(
                    f"[{dt}] {OPERATION_LABELS.get(op.operation_type, str(op.operation_type))}: "
                    f"{model} x{op.quantity} ({place}) (Пользователь - {op.user_name})"
                )
            return "\n".join(lines) or "История пуста."
        finally:
            session.close()

    text = await asyncio.to_thread(build)
    await send_long_message(message, text, reply_markup=reports_menu_keyboard())

def build_excel_report() -> str:
    session = SessionLocal()
    try:
        ops_rows = (
            session.query(
                Operation.operation_type,
                Operation.quantity,
                Operation.created_at,
                Cartridge.model.label("cartridge_model"),
                Warehouse.name.label("warehouse_name"),
                InstallAddress.location.label("install_location"),
            )
            .join(Cartridge)
            .outerjoin(Warehouse)
            .outerjoin(InstallAddress)
            .order_by(Operation.id)
            .all()
        )

        total_by_model = {}
        stocks_by_wh = {}
        expenses_by_branch = {}

        for row in ops_rows:
            model = row.cartridge_model
            qty = row.quantity
            op_type = row.operation_type

            sign = 0
            if op_type in (OperationType.INIT, OperationType.IN):
                sign = 1
            elif op_type in (OperationType.OUT, OperationType.WRITE_OFF):
                sign = -1

            # сводка
            total_by_model[model] = total_by_model.get(model, 0) + sign * qty

            # по складам
            wh = row.warehouse_name or "Без склада"
            stocks_by_wh.setdefault(wh, {})
            stocks_by_wh[wh][model] = stocks_by_wh[wh].get(model, 0) + sign * qty

            # расходы по филиалам
            if op_type == OperationType.OUT:
                location = row.install_location or ""
                if " / " in location:
                    branch, place = location.split(" / ", 1)
                else:
                    branch, place = location, ""

                branch = (branch or "Без адреса").strip()
                expenses_by_branch.setdefault(branch, []).append(
                    {
                        "Наименование картриджа": model,
                        "Количество": qty,
                        "Место установки": place.strip(),
                        "Дата установки": row.created_at.date() if row.created_at else None,
                    }
                )

        tmp = tempfile.NamedTemporaryFile(
            suffix=".xlsx", delete=False, prefix="cartridge_report_"
        )
        tmp_path = tmp.name
        tmp.close()

        with pd.ExcelWriter(tmp_path, engine="xlsxwriter") as writer:
            # Сводка
            df_summary = pd.DataFrame(
                [
                    {"Модель": m, "Остаток": q}
                    for m, q in total_by_model.items()
                    if q != 0
                ]
            )
            df_summary.to_excel(writer, index=False, sheet_name="Остатки сводка")

            # Склады
            for wh, items in stocks_by_wh.items():
                df_wh = pd.DataFrame(
                    [
                        {"Модель": m, "Количество": q}
                        for m, q in items.items()
                        if q != 0
                    ]
                )
                df_wh.to_excel(
                    writer,
                    index=False,
                    sheet_name=f"Склад {wh}"[:31],
                )

            # Расходы
            for branch, rows in expenses_by_branch.items():
                pd.DataFrame(rows).to_excel(
                    writer,
                    index=False,
                    sheet_name=f"Расход {branch}"[:31],
                )

        return tmp_path

    finally:
        session.close()

async def export_excel(message: Message):
    await message.answer("⏳ Формирую Excel-отчёт...")

    file_path = await asyncio.to_thread(
        build_excel_report
    )

    file = FSInputFile(file_path, filename="cartridge_report.xlsx")

    await message.answer_document(
        file,
        caption="📊 Отчёт по картриджам",
        reply_markup=reports_menu_keyboard()
    )