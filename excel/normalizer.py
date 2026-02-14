def normalize_cartridge_name(raw) -> str | None:
    """
    Приводит название картриджа к каноническому виду.
    Принимает как строки, так и числа (коды вида 210, 211 и т.п.).
    Пустые значения возвращают None.
    """
    # Числовые/другие типы переводим в строку
    if not isinstance(raw, str):
        raw = str(raw)

    name = raw.upper()
    name = name.replace("-", " ")
    name = name.replace("_", " ")
    name = " ".join(name.split())

    # Частные кейсы
    name = name.replace(" A", "A")
    name = name.replace(" B", "B")

    # Пустая строка нам не нужна
    name = name.strip()
    return name or None
