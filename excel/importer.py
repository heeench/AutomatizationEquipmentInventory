import re
from datetime import datetime, date as dt_date

import pandas as pd
from dateutil import parser
from db.models import (
    Operation, OperationType,
    Cartridge, InstallAddress,
    Warehouse
)
from excel.adress_builder import build_install_address
from excel.normalizer import normalize_cartridge_name

IMPORT_USER_ID = 835642767
IMPORT_USER_NAME = "excel_import"


class ExcelImporter:

    def __init__(self, path: str, session):
        self.xls = pd.ExcelFile(path)
        self.session = session

    def import_cartridges(self):
        cartridge_names = set()

        for sheet in self.xls.sheet_names:
            df = pd.read_excel(self.xls, sheet)

            # Помощник: находим реальное имя колонки по логическому имени (без учёта регистра)
            def find_column(df, logical_name: str):
                logical = logical_name.strip().lower()
                for col in df.columns:
                    if isinstance(col, str) and col.strip().lower() == logical:
                        return col
                return None

            # --- Листы Склад ---
            if sheet.lower().startswith("склад"):
                # читаем как legacy, чтобы отрезать 2 строки шапки
                df0 = pd.read_excel(self.xls, sheet_name=sheet, header=None)

                # если это шаблон, там есть заголовки - используем обычное чтение
                df_try = pd.read_excel(self.xls, sheet_name=sheet)
                if self._is_template_sheet(df_try):
                    model_col = self._find_column(df_try, "модель")
                    if model_col:
                        for raw_name in df_try[model_col].dropna():
                            normalized = normalize_cartridge_name(raw_name)
                            if normalized:
                                cartridge_names.add(normalized)
                else:
                    # legacy: модели начинаются с 3-й строки, 1-й колонки
                    for raw_name in df0.iloc[2:, 0].dropna():
                        normalized = normalize_cartridge_name(raw_name)
                        if normalized:
                            cartridge_names.add(normalized)

            # --- Листы Расход ---
            elif sheet.lower().startswith("расход"):
                name_col = find_column(df, "Наименование Катриджа")
                if not name_col:
                    continue

                for raw_name in df[name_col].dropna():
                    normalized = normalize_cartridge_name(raw_name)
                    if normalized:
                        cartridge_names.add(normalized)

            # --- Остальные листы игнорируем ---
            else:
                continue

        self._save_cartridges(cartridge_names)

    def _save_cartridges(self, names: set):
        existing = {
            c.model for c in self.session.query(Cartridge).all()
        }

        for name in names:
            if name not in existing:
                self.session.add(Cartridge(model=name))

        self.session.commit()

    def import_warehouses(self):
        names = set()

        for sheet in self.xls.sheet_names:
            if sheet.lower().startswith("склад"):
                name = sheet.replace("Склад", "").strip()
                names.add(name)

        for name in names:
            if not self.session.query(Warehouse).filter_by(name=name).first():
                self.session.add(Warehouse(name=name))

        self.session.commit()

    def get_or_create_cartridge(self, model: str) -> Cartridge:
        cartridge = self.session.query(Cartridge) \
            .filter_by(model=model).first()

        if cartridge:
            return cartridge

        cartridge = Cartridge(model=model)
        self.session.add(cartridge)
        self.session.flush()  # получаем id

        print(f"[WARN] Cartridge created on the fly: {model}")

        return cartridge

    def import_initial_stock(self):
        """
        Импорт начальных остатков со складских листов Excel.

        Логика:
        INIT = начальное количество на складе
        install_address НЕ используется
        """

        for sheet in self.xls.sheet_names:
            if not sheet.lower().startswith("склад"):
                continue

            warehouse_name = sheet.replace("Склад", "").strip()

            warehouse = self.session.query(Warehouse) \
                .filter_by(name=warehouse_name) \
                .first()

            if not warehouse:
                print(f"[WARN] Склад '{warehouse_name}' не найден. Лист пропущен.")
                continue

            df = pd.read_excel(self.xls, sheet)

            imported = 0

            for _, row in df.iterrows():
                raw_name = row.iloc[0]
                raw_qty = row.iloc[1]

                if pd.isna(raw_name) or pd.isna(raw_qty):
                    continue

                cartridge_name = normalize_cartridge_name(raw_name)

                if not cartridge_name:
                    continue

                cartridge = self.get_or_create_cartridge(cartridge_name)

                # --- корректный парсинг количества ---
                try:
                    qty_val = float(raw_qty)
                except (TypeError, ValueError):
                    continue

                if pd.isna(qty_val):
                    continue

                quantity = abs(int(qty_val))  # защита от отрицательных

                if quantity == 0:
                    continue

                # --- СОЗДАЁМ INIT ---
                op = Operation(
                    operation_type=OperationType.INIT,  # ✅ ключевое исправление
                    cartridge_id=cartridge.id,
                    warehouse_id=warehouse.id,
                    quantity=quantity,
                    comment="Импорт начальных остатков из Excel",
                    user_id=IMPORT_USER_ID,
                    user_name=IMPORT_USER_NAME
                )

                self.session.add(op)
                imported += 1

            print(f"[INFO] С листа '{sheet}' импортировано INIT операций: {imported}")

        self.session.commit()

    def get_or_create_install_address(self, location: str) -> InstallAddress:
        address = self.session.query(InstallAddress)\
            .filter_by(location=location).first()

        if address:
            return address

        address = InstallAddress(location=location)
        self.session.add(address)
        self.session.flush()  # получаем id

        return address

    def normalize_name(self: str) -> str:
        if not self:
            return ""

        self = self.lower().strip()
        self = self.replace("склад", "")
        self = " ".join(self.split())  # убираем двойные пробелы

        return self

    def import_expenses(self):

        def find_column(df, logical_name: str):
            logical = logical_name.strip().lower()
            for col in df.columns:
                if isinstance(col, str) and col.strip().lower() == logical:
                    return col
            return None

        for sheet in self.xls.sheet_names:
            if not sheet.lower().startswith("расход"):
                continue

            # ✅ Получаем имя склада из названия листа
            # "Расход пионерская" -> "пионерская"
            warehouse_name = sheet[len("Расход"):].strip()
            warehouse_name_norm = normalize_name(warehouse_name)

            warehouse = None

            # ✅ Ищем склад в базе
            for w in self.session.query(Warehouse).all():
                if normalize_name(w.name) == warehouse_name_norm:
                    warehouse = w
                    break

            if not warehouse:
                print(f"[WARN] Склад '{warehouse_name}' не найден для листа '{sheet}'. Лист пропущен.")
                continue

            # 👉 дальше импорт расходов для найденного склада
            print(f"[INFO] Импорт расходов для склада: {warehouse.name}")

            df = pd.read_excel(self.xls, sheet)

            name_col = find_column(df, "Наименование Катриджа")
            qty_col = find_column(df, "Количество")
            place_col = find_column(df, "Место установки")
            date_col = find_column(df, "Дата установки")

            if not name_col or not qty_col:
                print(f"[WARN] На листе '{sheet}' нет обязательных колонок.")
                continue

            imported = 0

            for _, row in df.iterrows():
                raw_name = row.get(name_col)
                raw_qty = row.get(qty_col)

                if pd.isna(raw_name) or pd.isna(raw_qty):
                    continue

                cartridge_name = normalize_cartridge_name(raw_name)

                if not cartridge_name:
                    continue

                cartridge = self.get_or_create_cartridge(cartridge_name)

                # --- корректный парсинг количества ---
                try:
                    qty_val = float(raw_qty)
                except (TypeError, ValueError):
                    continue

                if pd.isna(qty_val):
                    continue

                quantity = abs(int(qty_val))

                if quantity == 0:
                    continue

                # --- адрес установки ---
                location = build_install_address(
                    sheet_name=sheet,
                    raw_place=row.get(place_col) if place_col else None
                )
                address = self.get_or_create_install_address(location)

                # --- дата ---
                created_at = None
                if date_col and pd.notna(row.get(date_col)):
                    created_at = parser.parse(str(row.get(date_col)))

                # --- СОЗДАЁМ OUT ---
                op = Operation(
                    operation_type=OperationType.OUT,
                    cartridge_id=cartridge.id,
                    warehouse_id=warehouse.id,  # ✅ правильный склад
                    install_address_id=address.id,
                    quantity=quantity,
                    created_at=created_at,
                    comment="Импорт расхода из Excel",
                    user_id=IMPORT_USER_ID,
                    user_name=IMPORT_USER_NAME
                )

                self.session.add(op)
                imported += 1

            print(f"[INFO] С листа '{sheet}' импортировано операций расхода: {imported}")

        self.session.commit()

    from datetime import datetime, date as dt_date

    def _try_parse_date(self, raw) -> datetime | None:
        """Парсит дату из значения ячейки Excel. Возвращает datetime(YYYY,MM,DD) или None."""
        if pd.isna(raw):
            return None
        if isinstance(raw, datetime):
            d = raw
        elif isinstance(raw, dt_date):
            d = datetime(raw.year, raw.month, raw.day)
        else:
            s = str(raw).strip()
            try:
                d2 = parser.parse(s, dayfirst=True)
                d = datetime(d2.year, d2.month, d2.day)
            except Exception:
                return None

        # защита от мусорных дат
        if d.year < 2000 or d.year > 2100:
            return None
        return d

    def _legacy_warehouse_has_dates(self, sheet: str) -> bool:
        """
        Проверяем, есть ли во 2-й строке заголовка даты (старый формат склада).
        """
        df = pd.read_excel(self.xls, sheet_name=sheet, header=None)
        if df.shape[0] < 3 or df.shape[1] < 3:
            return False

        header_row = df.iloc[1].tolist()  # 2-я строка
        for col_idx in range(2, df.shape[1]):  # начиная с 3-й колонки
            d = self._try_parse_date(header_row[col_idx] if col_idx < len(header_row) else None)
            if d:
                return True
        return False

    def _import_stock_legacy_with_dates(self, sheet: str, warehouse: Warehouse):
        """
        Старый формат склада (как в исходном Excel):
        - 1-я строка: подписи
        - 2-я строка: даты приходов начиная с колонки 3
        - далее строки: модель | остаток | приход по датам...
        Импортируем IN по датам (created_at = дата колонки).
        """
        df = pd.read_excel(self.xls, sheet_name=sheet, header=None)
        header_row = df.iloc[1].tolist()

        col_dates: dict[int, datetime] = {}
        for col_idx in range(2, df.shape[1]):
            raw = header_row[col_idx] if col_idx < len(header_row) else None
            d = self._try_parse_date(raw)
            if d:
                col_dates[col_idx] = d

        if not col_dates:
            print(f"[WARN] '{sheet}': не нашли даты приходов во 2-й строке, пропускаю.")
            return

        imported_in = 0
        skipped_dup = 0

        # данные идут с 3-й строки (индекс 2)
        for r in range(2, df.shape[0]):
            raw_model = df.iat[r, 0]
            if pd.isna(raw_model):
                continue

            model = normalize_cartridge_name(raw_model)
            if not model:
                continue

            cartridge = self.get_or_create_cartridge(model)

            for col_idx, created_at in col_dates.items():
                raw_qty = df.iat[r, col_idx]
                if pd.isna(raw_qty):
                    continue
                try:
                    qty = int(float(raw_qty))
                except Exception:
                    continue
                if qty <= 0:
                    continue

                if self._op_exists(OperationType.IN, cartridge.id, warehouse.id, created_at, qty):
                    skipped_dup += 1
                    continue

                self.session.add(Operation(
                    operation_type=OperationType.IN,
                    cartridge_id=cartridge.id,
                    warehouse_id=warehouse.id,
                    quantity=qty,
                    created_at=created_at,
                    comment="Импорт прихода из Excel (legacy склад)",
                    user_id=IMPORT_USER_ID,
                    user_name=IMPORT_USER_NAME
                ))
                imported_in += 1

        print(f"[INFO] LEGACY DATES: '{warehouse.name}' / '{sheet}' -> IN: {imported_in}, дублей: {skipped_dup}")

    def _find_column(self, df, logical_name: str):
        logical = logical_name.strip().lower()
        for col in df.columns:
            if isinstance(col, str) and col.strip().lower() == logical:
                return col
        return None

    def _is_template_sheet(self, df) -> bool:
        """
        Новый шаблон имеет заголовки: Модель, Остаток, дальше годы/даты.
        Старый формат складов обычно без явных заголовков и читается header=None.
        """
        col_model = self._find_column(df, "модель")
        # В шаблоне столбцы строковые. В старом формате часто df.columns = [0,1,2,...]
        return col_model is not None

    def _parse_incoming_col_date(self, col_name: str) -> datetime | None:
        """
        Возвращает datetime для колонки поступления:
        - "2025" -> 01.01.2025
        - "18.02.2026" -> 18.02.2026
        """
        if not isinstance(col_name, str):
            return None

        s = col_name.strip()

        # год
        if re.fullmatch(r"\d{4}", s):
            y = int(s)
            # можно поменять на datetime(y, 12, 31) если удобнее
            return datetime(y, 1, 1)

        # дата
        try:
            dt = parser.parse(s, dayfirst=True)
            # отсекаем мусорные даты
            if dt.year < 2000 or dt.year > 2100:
                return None
            return datetime(dt.year, dt.month, dt.day)
        except Exception:
            return None

    def _op_exists(self, operation_type, cartridge_id, warehouse_id, created_at, quantity) -> bool:
        """
        Простая дедупликация для операций, созданных импортом.
        """
        return self.session.query(Operation).filter(
            Operation.operation_type == operation_type,
            Operation.cartridge_id == cartridge_id,
            Operation.warehouse_id == warehouse_id,
            Operation.created_at == created_at,
            Operation.quantity == quantity,
            Operation.user_name == IMPORT_USER_NAME,
        ).first() is not None

    # ---------- основной метод импорта из шаблона ----------

    def import_stock_template(self, import_init_from_balance: bool = False):
        for sheet in self.xls.sheet_names:
            if not sheet.lower().startswith("склад"):
                continue

            warehouse_name = sheet.replace("Склад", "").strip()
            warehouse = self.session.query(Warehouse).filter_by(name=warehouse_name).first()
            if not warehouse:
                print(f"[WARN] Склад '{warehouse_name}' не найден. Лист '{sheet}' пропущен.")
                continue

            # 1) пробуем шаблон (с заголовками)
            df_try = pd.read_excel(self.xls, sheet_name=sheet)

            if self._is_template_sheet(df_try):
                self._import_stock_template_sheet(df_try, warehouse, sheet, import_init_from_balance)

            else:
                # 2) если старый склад с датами во 2-й строке — импортируем IN по датам
                if self._legacy_warehouse_has_dates(sheet):
                    self._import_stock_legacy_with_dates(sheet, warehouse)
                else:
                    # 3) иначе считаем это старым "2 колонки" -> INIT
                    self._import_stock_legacy_init(sheet, warehouse)

        self.session.commit()

    def _import_stock_legacy_init(self, sheet: str, warehouse: Warehouse):
        """
        Ваш текущий import_initial_stock() в формате 'модель + количество' (INIT).
        Можно оставить как есть, но удобнее вынести внутрь.
        """
        df = pd.read_excel(self.xls, sheet_name=sheet, header=None)
        imported = 0

        for _, row in df.iterrows():
            raw_name = row.iloc[0] if len(row) > 0 else None
            raw_qty = row.iloc[1] if len(row) > 1 else None

            if pd.isna(raw_name) or pd.isna(raw_qty):
                continue

            cartridge_name = normalize_cartridge_name(raw_name)
            if not cartridge_name:
                continue

            cartridge = self.get_or_create_cartridge(cartridge_name)

            try:
                qty_val = float(raw_qty)
            except (TypeError, ValueError):
                continue

            if pd.isna(qty_val):
                continue

            quantity = abs(int(qty_val))
            if quantity == 0:
                continue

            # дедуп INIT (на всякий случай)
            created_at = datetime.utcnow()  # в старом формате точной даты нет
            # лучше НЕ дедупить по created_at (т.к. now всегда разный), поэтому просто создаём как раньше:
            op = Operation(
                operation_type=OperationType.INIT,
                cartridge_id=cartridge.id,
                warehouse_id=warehouse.id,
                quantity=quantity,
                comment="Импорт начальных остатков из Excel (legacy)",
                user_id=IMPORT_USER_ID,
                user_name=IMPORT_USER_NAME
            )
            self.session.add(op)
            imported += 1

        print(f"[INFO] LEGACY INIT: '{warehouse.name}' / лист '{sheet}' -> {imported} операций")

    def _import_stock_template_sheet(self, df: pd.DataFrame, warehouse: Warehouse, sheet: str,
                                     import_init_from_balance: bool):
        model_col = self._find_column(df, "модель")
        balance_col = self._find_column(df, "остаток")

        # определяем все колонки поступлений: все кроме Модель и Остаток
        incoming_cols = []
        for col in df.columns:
            if col == model_col or col == balance_col:
                continue
            created_at = self._parse_incoming_col_date(str(col))
            if created_at:
                incoming_cols.append((col, created_at))

        imported_in = 0
        imported_init = 0

        for _, row in df.iterrows():
            raw_model = row.get(model_col)
            if pd.isna(raw_model):
                continue

            cartridge_name = normalize_cartridge_name(raw_model)
            if not cartridge_name:
                continue

            cartridge = self.get_or_create_cartridge(cartridge_name)

            # 1) INIT из остатка (опционально)
            if import_init_from_balance and balance_col:
                raw_bal = row.get(balance_col)
                if pd.notna(raw_bal):
                    try:
                        bal = int(float(raw_bal))
                    except Exception:
                        bal = 0

                    if bal > 0:
                        # INIT ставим на 01.01 текущего года (или можно взять datetime.utcnow())
                        init_dt = datetime(datetime.utcnow().year, 1, 1)

                        if not self._op_exists(OperationType.INIT, cartridge.id, warehouse.id, init_dt, bal):
                            self.session.add(Operation(
                                operation_type=OperationType.INIT,
                                cartridge_id=cartridge.id,
                                warehouse_id=warehouse.id,
                                quantity=bal,
                                created_at=init_dt,
                                comment="Импорт INIT из шаблона (Остаток)",
                                user_id=IMPORT_USER_ID,
                                user_name=IMPORT_USER_NAME
                            ))
                            imported_init += 1

            # 2) IN по датам/годам
            for col, created_at in incoming_cols:
                raw_qty = row.get(col)
                if pd.isna(raw_qty):
                    continue
                try:
                    qty = int(float(raw_qty))
                except Exception:
                    continue
                if qty <= 0:
                    continue

                if self._op_exists(OperationType.IN, cartridge.id, warehouse.id, created_at, qty):
                    continue

                self.session.add(Operation(
                    operation_type=OperationType.IN,
                    cartridge_id=cartridge.id,
                    warehouse_id=warehouse.id,
                    quantity=qty,
                    created_at=created_at,
                    comment=f"Импорт прихода из шаблона ({col})",
                    user_id=IMPORT_USER_ID,
                    user_name=IMPORT_USER_NAME
                ))
                imported_in += 1

        print(f"[INFO] TEMPLATE: '{warehouse.name}' / лист '{sheet}' -> IN: {imported_in}, INIT: {imported_init}")

def normalize_name(name: str) -> str:
    if not name:
        return ""

    name = name.lower().strip()
    name = name.replace("склад", "")
    name = " ".join(name.split())  # убираем двойные пробелы

    return name

