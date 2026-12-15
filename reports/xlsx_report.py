import io
from openpyxl import Workbook


def build_xlsx_report(rows):
    wb = Workbook()
    ws = wb.active
    ws.title = "Результаты команд"
    ws.append(["Место", "Команда", "Организация", "Сумма баллов", "Посылок", "Успешных (OK)"])

    for idx, r in enumerate(rows, start=1):
        ws.append([
            idx,
            r["team_name"],
            r["organization"],
            int(r["total_score"]),
            int(r["submissions_count"]),
            int(r["ok_count"]),
        ])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf
