import io
import os
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def register_cyrillic_font():
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            pdfmetrics.registerFont(TTFont("CyrFont", path))
            return "CyrFont"
    return "Helvetica"


def build_pdf_report(rows, tournament_id=None):
    """Формирует файл .pdf с итоговой таблицей команд и возвращает буфер BytesIO."""
    font_name = register_cyrillic_font()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    title_text = (
        f"Отчёт по результатам команд (Турнир #{tournament_id})"
        if tournament_id
        else "Отчёт по результатам команд (Турнирная система)"
    )

    y = height - 50
    c.setFont(font_name, 14)
    c.drawString(40, y, title_text)

    y -= 30
    c.setFont(font_name, 10)
    c.drawString(40, y, "Место")
    c.drawString(85, y, "Команда")
    c.drawString(230, y, "Организация")
    c.drawString(350, y, "Баллы")
    c.drawString(410, y, "Посылок")
    c.drawString(475, y, "OK")

    y -= 10
    c.line(40, y, width - 40, y)
    y -= 20

    for idx, r in enumerate(rows, start=1):
        if y < 60:
            c.showPage()
            y = height - 50
            c.setFont(font_name, 10)
        c.drawString(40, y, str(idx))
        c.drawString(85, y, str(r["team_name"])[:24])
        c.drawString(230, y, str(r["organization"])[:20])
        c.drawString(350, y, str(r["total_score"]))
        c.drawString(410, y, str(r["submissions_count"]))
        c.drawString(475, y, str(r["ok_count"]))
        y -= 20

    c.save()
    buf.seek(0)
    return buf
