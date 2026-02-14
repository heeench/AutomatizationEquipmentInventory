import html
from aiogram import types

def format_table(headers, rows):
    col_widths = [max(len(str(h)), *(len(str(row[i])) for row in rows)) for i, h in enumerate(headers)]
    header_line = " | ".join(f"{h:<{col_widths[i]}}" for i, h in enumerate(headers))
    sep_line = " | ".join("-" * col_widths[i] for i in range(len(headers)))
    lines = [header_line, sep_line]
    for row in rows:
        lines.append(" | ".join(f"{str(c):<{col_widths[i]}}" for i, c in enumerate(row)))
    return lines

async def send_long_message(message: types.Message, text: str, reply_markup=None) -> None:
    if not text:
        await message.answer("Пустой отчёт.", reply_markup=reply_markup)
        return

    max_len = 4000
    chunks = []
    current, current_len = [], 0
    for line in text.splitlines(keepends=True):
        if current_len + len(line) > max_len and current:
            chunks.append("".join(current))
            current = [line]
            current_len = len(line)
        else:
            current.append(line)
            current_len += len(line)
    if current:
        chunks.append("".join(current))

    for i, chunk in enumerate(chunks):
        km = reply_markup if i == 0 else None
        escaped = html.escape(chunk)
        await message.answer(f"<pre>{escaped}</pre>", reply_markup=km)
