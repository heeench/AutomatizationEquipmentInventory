from db.session import SessionLocal
from db.init_db import init_db
from excel.importer import ExcelImporter

if __name__ == "__main__":
    init_db()
    session = SessionLocal()

    importer = ExcelImporter(
        path="/Users/davidkopeyka/Downloads/Катриджи ЧБ.xlsx",
        session=session
    )

    importer.import_cartridges()
    importer.import_warehouses()

    # Новый универсальный импорт складов:
    # - старый формат -> INIT
    # - новый шаблон -> IN по датам/годам (+ опционально INIT из Остатка)
    importer.import_stock_template(import_init_from_balance=False)

    importer.import_expenses()
    session.close()
