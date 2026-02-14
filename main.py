from db.session import SessionLocal
from db.init_db import init_db
from excel.importer import ExcelImporter


if __name__ == "__main__":
    # Гарантируем, что таблицы существуют перед импортом
    init_db()

    session = SessionLocal()

    importer = ExcelImporter(
        path="/Users/davidkopeyka/Downloads/Катриджи ЧБ.xlsx",
        session=session
    )

    importer.import_cartridges()
    importer.import_warehouses()
    importer.import_initial_stock()
    importer.import_expenses()

    session.close()

