def build_install_address(sheet_name: str, raw_place: str) -> str:
    """
    Формирует адрес установки на основе имени листа и ячейки "Место установки".
    Примеры:
      лист "расход пионерская" + место "Кабинет 101" -> "пионерская / Кабинет 101"
      лист "расход московская" + пустое место -> "московская"
    """
    # Берём имя листа и аккуратно убираем ведущие варианты слова "расход"
    base = sheet_name.strip()

    prefixes = ["расход ", "Расход ", "РАСХОД "]
    for prefix in prefixes:
        if base.startswith(prefix):
            base = base[len(prefix):].strip()
            break

    # Если в Excel заполнена колонка "Место установки" – добавляем её
    if isinstance(raw_place, str) and raw_place.strip():
        return f"{base} / {raw_place.strip()}"

    # Иначе используем только базу (по сути – филиал по имени листа)
    return base