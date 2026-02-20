import asyncio
import re
import tempfile
from datetime import datetime, date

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

# report_service.py (или вынесите в отдельный модуль и импортируйте)
import tempfile
from datetime import datetime
import pandas as pd

from db.session import SessionLocal
from db.models import Operation, Cartridge, Warehouse, InstallAddress, OperationType


def _fmt_date(dt: datetime) -> str:
    return dt.strftime("%d.%m.%Y")


def _incoming_col_key(dt: datetime, current_year: int) -> str:
    """
    Прошлые годы -> "YYYY"
    Текущий год  -> "dd.mm.yyyy"
    """
    d = dt.date()
    return str(d.year) if d.year < current_year else d.strftime("%d.%m.%Y")


def _warehouse_order(names: list[str]) -> list[str]:
    wanted = ["Гагарина", "Пионерская", "Московская"]
    wanted_lower = [x.lower() for x in wanted]

    real_map = {n.lower(): n for n in names}
    ordered = []

    for w in wanted_lower:
        if w in real_map:
            ordered.append(real_map[w])

    rest = sorted([n for n in names if n not in ordered])
    return ordered + rest


def build_excel_template_report() -> str:
    """
    Экспорт "как исходный файл":
    - Общая сводка (с инструкцией сверху)
    - Склад X: Картридж | Количество | <колонки приходов из БД>
        * прошлые годы схлопнуты в YYYY
        * текущий год по датам dd.mm.yyyy
    - Расход X: колонки под ваш импортер
    """
    session = SessionLocal()
    try:
        current_year = date.today().year  # если нужно фиксировать — поставь явно, например 2026

        # ---- склады
        wh_names = [w.name for w in session.query(Warehouse).order_by(Warehouse.name).all()]
        wh_names = _warehouse_order(wh_names)

        # ---- все картриджи
        all_models = [c.model for c in session.query(Cartridge).order_by(Cartridge.model).all()]

        # ---- операции приходов (для колонок)
        incoming_ops = (
            session.query(Operation)
            .filter(Operation.operation_type.in_([OperationType.IN, OperationType.INIT]))
            .all()
        )

        # ---- соберём колонки приходов со схлопыванием
        incoming_cols_set = set()
        for op in incoming_ops:
            if op.created_at:
                incoming_cols_set.add(_incoming_col_key(op.created_at, current_year))

        year_cols = sorted([c for c in incoming_cols_set if re.fullmatch(r"\d{4}", str(c))], key=int)

        def _parse_date_col(s: str):
            return datetime.strptime(s, "%d.%m.%Y")

        day_cols = sorted(
            [c for c in incoming_cols_set if not re.fullmatch(r"\d{4}", str(c))],
            key=_parse_date_col
        )

        date_cols = year_cols + day_cols  # <-- дальше используем как "колонки приходов"

        # ---- операции по складам (остатки + расходы)
        ops_all = (
            session.query(Operation, Cartridge.model, Warehouse.name, InstallAddress.location)
            .join(Cartridge, Operation.cartridge_id == Cartridge.id)
            .join(Warehouse, Operation.warehouse_id == Warehouse.id)
            .outerjoin(InstallAddress, Operation.install_address_id == InstallAddress.id)
            .all()
        )

        balance: dict[str, dict[str, int]] = {wh: {} for wh in wh_names}
        incoming_by_date: dict[str, dict[str, dict[str, int]]] = {wh: {} for wh in wh_names}
        expenses_rows: dict[str, list[dict]] = {wh: [] for wh in wh_names}

        for op, model, wh, location in ops_all:
            if wh not in balance:
                continue

            # остаток
            sign = 0
            if op.operation_type in (OperationType.IN, OperationType.INIT):
                sign = 1
            elif op.operation_type in (OperationType.OUT, OperationType.WRITE_OFF):
                sign = -1
            balance[wh][model] = balance[wh].get(model, 0) + sign * int(op.quantity)

            # приход (схлопывание прошлых лет)
            if op.operation_type in (OperationType.IN, OperationType.INIT) and op.created_at:
                col = _incoming_col_key(op.created_at, current_year)
                incoming_by_date[wh].setdefault(model, {})
                incoming_by_date[wh][model][col] = incoming_by_date[wh][model].get(col, 0) + int(op.quantity)

            # расход-листы
            if op.operation_type == OperationType.OUT:
                place = ""
                if isinstance(location, str) and " / " in location:
                    _, place = location.split(" / ", 1)
                elif isinstance(location, str):
                    place = location

                expenses_rows[wh].append({
                    "Наименование Катриджа": model,
                    "Количество": int(op.quantity),
                    "Место установки": (place or "").strip(),
                    "Дата установки": _fmt_date(op.created_at) if op.created_at else "",
                })

        # ---- общая сводка
        total_by_model: dict[str, int] = {}
        for wh in wh_names:
            for model, qty in balance[wh].items():
                total_by_model[model] = total_by_model.get(model, 0) + qty

        # ---- файл
        tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False, prefix="cartridge_report_")
        tmp_path = tmp.name
        tmp.close()

        with pd.ExcelWriter(tmp_path, engine="xlsxwriter") as writer:
            wb = writer.book

            # ===== стили (минимализм) =====
            title_fmt = wb.add_format({
                "bold": True, "font_size": 14, "align": "center", "valign": "vcenter",
                "border": 1, "bg_color": "#F3F4F6"
            })
            info_fmt = wb.add_format({
                "text_wrap": True, "valign": "top", "border": 1, "bg_color": "#FAFAFA"
            })

            header_fmt = wb.add_format({
                "bold": True, "align": "center", "valign": "vcenter",
                "border": 1, "text_wrap": True, "bg_color": "#F3F4F6"
            })

            # базовые
            text_fmt = wb.add_format({"border": 1})
            int_fmt = wb.add_format({"border": 1, "num_format": "0"})
            date_text_fmt = wb.add_format({"border": 1, "align": "center"})

            # подсветка ключевых колонок
            model_col_fmt = wb.add_format({"border": 1, "bg_color": "#F8FAFC"})  # очень светлый
            qty_col_fmt = wb.add_format(
                {"border": 1, "num_format": "0", "bg_color": "#F0FDF4"})  # очень светлый зелёный

            # подсветка колонок приходов
            year_col_fmt = wb.add_format({"border": 1, "num_format": "0", "bg_color": "#F5F5F5"})  # агрегаты
            day_col_fmt = wb.add_format(
                {"border": 1, "num_format": "0", "bg_color": "#F8FBFF"})  # даты (почти белый голубой)

            # =========================================================
            # Лист 1: Общая сводка + инструкция
            # =========================================================
            sheet_summary = "Общая сводка"
            ws = wb.add_worksheet(sheet_summary)
            writer.sheets[sheet_summary] = ws

            ws.merge_range(0, 0, 0, 5, "Шаблон учёта картриджей — как работать с файлом", title_fmt)
            ws.merge_range(
                1, 0, 4, 5,
                "• Листы «Склад …»: строки = картриджи, колонка «Количество» = текущий остаток.\n"
                "  Колонки приходов:\n"
                "   - прошлые годы: одна колонка YYYY (сумма приходов за год)\n"
                "   - текущий год: даты dd.mm.yyyy (приход по дням)\n"
                "• В течение года добавляются новые даты (dd.mm.yyyy).\n"
                "• Листы «Расход …» сформированы в формате, совместимом с импортом расходов.",
                info_fmt
            )

            start_row = 6
            summary_rows = [[m, int(total_by_model.get(m, 0))] for m in all_models]
            df_summary = pd.DataFrame(summary_rows, columns=["Модель", "Остаток"])
            df_summary.to_excel(writer, index=False, sheet_name=sheet_summary, startrow=start_row)

            ws.set_row(start_row, 24, header_fmt)
            ws.freeze_panes(start_row + 1, 0)
            ws.autofilter(start_row, 0, start_row, 1)
            ws.set_column(0, 0, 40, model_col_fmt)
            ws.set_column(1, 1, 14, qty_col_fmt)

            for r in range(start_row + 1, start_row + 1 + len(df_summary)):
                ws.set_row(r, None, text_fmt)

            # =========================================================
            # Листы складов
            # =========================================================
            for wh in wh_names:
                sheet_name = f"Склад {wh}"[:31]

                rows = []
                for model in all_models:
                    row = {
                        "Картридж": model,
                        "Количество": int(balance.get(wh, {}).get(model, 0)),
                    }
                    for c in date_cols:
                        row[c] = int(incoming_by_date.get(wh, {}).get(model, {}).get(c, 0))
                    rows.append(row)

                df_wh = pd.DataFrame(rows, columns=["Картридж", "Количество"] + date_cols)
                df_wh.to_excel(writer, index=False, sheet_name=sheet_name)

                wsw = writer.sheets[sheet_name]
                wsw.freeze_panes(1, 2)
                wsw.autofilter(0, 0, 0, len(df_wh.columns) - 1)

                wsw.set_row(0, 24, header_fmt)

                # Картридж / Количество
                wsw.set_column(0, 0, 40, model_col_fmt)
                wsw.set_column(1, 1, 12, qty_col_fmt)

                # Колонки приходов: сначала годы, потом даты
                if date_cols:
                    start_idx = 2
                    # year_cols у нас уже есть в функции (список колонок-годов)
                    year_count = len(year_cols)
                    day_count = len(date_cols) - year_count

                    if year_count > 0:
                        wsw.set_column(start_idx, start_idx + year_count - 1, 12, year_col_fmt)

                    if day_count > 0:
                        day_start = start_idx + year_count
                        wsw.set_column(day_start, day_start + day_count - 1, 12, day_col_fmt)

            # =========================================================
            # Листы расходов
            # =========================================================
            for wh in wh_names:
                sheet_name = f"Расход {wh}"[:31]
                df_exp = pd.DataFrame(expenses_rows.get(wh, []), columns=[
                    "Наименование Катриджа", "Количество", "Место установки", "Дата установки"
                ])

                if df_exp.empty:
                    df_exp = pd.DataFrame([], columns=[
                        "Наименование Катриджа", "Количество", "Место установки", "Дата установки"
                    ])

                df_exp.to_excel(writer, index=False, sheet_name=sheet_name)

                wse = writer.sheets[sheet_name]
                wse.freeze_panes(1, 0)
                wse.autofilter(0, 0, 0, 3)

                wse.set_row(0, 24, header_fmt)
                wse.set_column(0, 0, 40, model_col_fmt)
                wse.set_column(1, 1, 12, int_fmt)
                wse.set_column(2, 2, 30, text_fmt)
                wse.set_column(3, 3, 14, date_text_fmt)

        return tmp_path

    finally:
        session.close()

async def export_excel(message: Message):
    await message.answer("⏳ Формирую Excel-отчёт...")

    file_path = await asyncio.to_thread(build_excel_template_report)

    file = FSInputFile(file_path, filename="cartridge_report.xlsx")

    await message.answer_document(
        file,
        caption="📊 Отчёт по картриджам",
        reply_markup=reports_menu_keyboard()
    )
