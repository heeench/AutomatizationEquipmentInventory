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
                for raw_name in df.iloc[:, 0].dropna():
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
        for sheet in self.xls.sheet_names:
            if not sheet.lower().startswith("склад"):
                continue

            warehouse_name = sheet.replace("Склад", "").strip()
            warehouse = self.session.query(Warehouse) \
                .filter_by(name=warehouse_name).one()

            df = pd.read_excel(self.xls, sheet)

            for _, row in df.iterrows():
                raw_name = row.iloc[0]
                raw_qty = row.iloc[1]

                if pd.isna(raw_name) or pd.isna(raw_qty):
                    continue

                cartridge_name = normalize_cartridge_name(raw_name)

                if not cartridge_name:
                    continue

                cartridge = self.get_or_create_cartridge(cartridge_name)

                quantity = int(0 if pd.isna(row.iloc[1]) else row.iloc[1])

                # Получаем склад (пример: по названию листа или другой логике)
                warehouse = self.session.query(Warehouse).filter_by(name=warehouse_name).first()  # <- если есть связь

                location = build_install_address(
                    sheet_name=sheet,
                    raw_place=row.get(raw_name) if raw_qty else None
                )
                address = self.get_or_create_install_address(location)

                op = Operation(
                    operation_type=OperationType.OUT,
                    cartridge_id=cartridge.id,
                    warehouse_id=warehouse.id if warehouse else None,  # <-- вот это нужно добавить
                    install_address_id=address.id,
                    quantity=quantity,
                    comment="Импорт расхода из Excel",
                    user_id=IMPORT_USER_ID,
                    user_name=IMPORT_USER_NAME
                )

                self.session.add(op)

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

    def import_expenses(self):
        # Локальный помощник для нечувствительного к регистру поиска колонок
        def find_column(df, logical_name: str):
            logical = logical_name.strip().lower()
            for col in df.columns:
                if isinstance(col, str) and col.strip().lower() == logical:
                    return col
            return None

        for sheet in self.xls.sheet_names:
            if not sheet.lower().startswith("расход"):
                continue

            df = pd.read_excel(self.xls, sheet)

            # Немного логирования, чтобы понимать, что именно обрабатывается
            print(f"[INFO] Обработка листа расхода: {sheet}")
            print(f"[INFO] Колонки листа '{sheet}': {list(df.columns)}")

            # Ищем реальные имена нужных колонок без учёта регистра
            name_col = find_column(df, "Наименование Катриджа")
            qty_col = find_column(df, "Количество")
            place_col = find_column(df, "Место установки")
            date_col = find_column(df, "Дата установки")

            if not name_col:
                print(f"[WARN] На листе '{sheet}' не найдена колонка 'Наименование Катриджа' (по любому регистру). Лист будет пропущен.")
                continue
            if not qty_col:
                print(f"[WARN] На листе '{sheet}' не найдена колонка 'Количество' (по любому регистру). Лист будет пропущен.")
                continue

            imported_count = 0
            for _, row in df.iterrows():
                raw_name = row.get(name_col)
                raw_qty = row.get(qty_col)

                # Пропускаем строки без названия или количества,
                # а также строки, где количество = NaN
                if pd.isna(raw_name) or pd.isna(raw_qty):
                    continue

                cartridge_name = normalize_cartridge_name(raw_name)

                # Если не удалось нормализовать название (например, не строка) – пропускаем строку
                if not cartridge_name:
                    print(f"[WARN] Пропуск строки на листе '{sheet}': не удалось получить нормализованное имя "
                          f"картриджа из значения {raw_name!r}")
                    continue

                # Пытаемся найти картридж, а если его нет – создаём "на лету",
                # как это делается при импорте начальных остатков.
                cartridge = self.session.query(Cartridge)\
                    .filter_by(model=cartridge_name).first()

                if not cartridge:
                    print(f"[WARN] Картридж '{cartridge_name}' не найден при импорте расхода с листа '{sheet}'. "
                          f"Будет создан автоматически.")
                    cartridge = self.get_or_create_cartridge(cartridge_name)

                # Количество может быть строкой/float/NaN – обрабатываем аккуратно
                try:
                    qty_val = float(raw_qty)
                except (TypeError, ValueError):
                    # Некорректное значение количества – пропускаем строку
                    continue

                if pd.isna(qty_val):
                    continue

                quantity = abs(int(qty_val))

                # Адрес установки
                location = build_install_address(
                    sheet_name=sheet,
                    raw_place=row.get(place_col) if place_col else None
                )
                address = self.get_or_create_install_address(location)

                # Дата
                created_at = None
                if date_col and pd.notna(row.get(date_col)):
                    created_at = parser.parse(str(row.get(date_col)))

                # Получаем склад по имени листа (пример)
                warehouse_name = sheet.replace("Склад", "").strip()  # или любая другая логика
                warehouse = self.session.query(Warehouse).filter_by(name=warehouse_name).first()

                op = Operation(
                    operation_type=OperationType.OUT,
                    cartridge_id=cartridge.id,
                    warehouse_id=warehouse.id if warehouse else None,  # <-- вот это нужно добавить
                    install_address_id=address.id,
                    quantity=quantity,
                    created_at=created_at,
                    comment="Импорт расхода из Excel",
                    user_id=IMPORT_USER_ID,
                    user_name=IMPORT_USER_NAME
                )

                self.session.add(op)

                imported_count += 1

            print(f"[INFO] С листа '{sheet}' импортировано операций расхода: {imported_count}")

        self.session.commit()
