from db.session import engine
from db.models import Base


def init_db() -> None:
    """
    Создаёт все таблицы в БД согласно моделям (если их ещё нет).
    Безопасно вызывать несколько раз.
    """
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    init_db()
    print("База данных инициализирована (таблицы созданы, если их не было).")


