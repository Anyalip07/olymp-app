import os
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, render_template, request, redirect, url_for, send_file, flash
from reports.xlsx_report import build_xlsx_report
from reports.pdf_report import build_pdf_report

app = Flask(__name__)
app.secret_key = "dev-secret-key-for-idz"

DB_CONFIG = {
    "host": "localhost",
    "dbname": "tournament_db",
    "user": "olymp_user",
    "password": os.environ.get("DB_PASSWORD", "olymp_pass"),
}

ALLOWED_STATUSES = {"planned", "running", "finished"}
ALLOWED_VERDICTS = {"OK", "WA", "TLE", "RE", "ML"}


def get_conn():
    """Открывает соединение с PostgreSQL и возвращает строки в виде словарей."""
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)


def fetch_standings(conn, tournament_id=None):
    """
    Считает итоговую таблицу команд:
    - исключает команды без участников из participants;
    - по каждой задаче берёт лучший балл (не выше max_score), чтобы повторные посылки не завышали сумму;
    - при необходимости фильтрует по конкретному турниру.
    """
    with conn.cursor() as cur:
        if tournament_id:
            cur.execute("""
                WITH teams_with_members AS (
                    SELECT DISTINCT team_id
                    FROM participants
                ),
                filtered_submissions AS (
                    SELECT s.*
                    FROM submissions s
                    JOIN tasks tk ON tk.id = s.task_id
                    WHERE tk.tournament_id = %s
                ),
                best_per_task AS (
                    SELECT
                        s.team_id,
                        s.task_id,
                        LEAST(MAX(s.score), tk.max_score) AS best_score
                    FROM filtered_submissions s
                    JOIN tasks tk ON tk.id = s.task_id
                    GROUP BY s.team_id, s.task_id, tk.max_score
                ),
                team_best_scores AS (
                    SELECT
                        team_id,
                        COALESCE(SUM(best_score), 0) AS total_score
                    FROM best_per_task
                    GROUP BY team_id
                ),
                team_submission_stats AS (
                    SELECT
                        team_id,
                        COUNT(id) AS submissions_count,
                        COUNT(id) FILTER (WHERE verdict = 'OK') AS ok_count
                    FROM filtered_submissions
                    GROUP BY team_id
                )
                SELECT
                    tm.id AS team_id,
                    tm.name AS team_name,
                    COALESCE(tm.organization, '—') AS organization,
                    COALESCE(tbs.total_score, 0) AS total_score,
                    COALESCE(tss.submissions_count, 0) AS submissions_count,
                    COALESCE(tss.ok_count, 0) AS ok_count
                FROM teams tm
                JOIN teams_with_members twm ON twm.team_id = tm.id
                LEFT JOIN team_best_scores tbs ON tbs.team_id = tm.id
                LEFT JOIN team_submission_stats tss ON tss.team_id = tm.id
                ORDER BY total_score DESC, ok_count DESC, tm.name ASC;
            """, (tournament_id,))
        else:
            cur.execute("""
                WITH teams_with_members AS (
                    SELECT DISTINCT team_id
                    FROM participants
                ),
                best_per_task AS (
                    SELECT
                        s.team_id,
                        s.task_id,
                        LEAST(MAX(s.score), tk.max_score) AS best_score
                    FROM submissions s
                    JOIN tasks tk ON tk.id = s.task_id
                    GROUP BY s.team_id, s.task_id, tk.max_score
                ),
                team_best_scores AS (
                    SELECT
                        team_id,
                        COALESCE(SUM(best_score), 0) AS total_score
                    FROM best_per_task
                    GROUP BY team_id
                ),
                team_submission_stats AS (
                    SELECT
                        team_id,
                        COUNT(id) AS submissions_count,
                        COUNT(id) FILTER (WHERE verdict = 'OK') AS ok_count
                    FROM submissions
                    GROUP BY team_id
                )
                SELECT
                    tm.id AS team_id,
                    tm.name AS team_name,
                    COALESCE(tm.organization, '—') AS organization,
                    COALESCE(tbs.total_score, 0) AS total_score,
                    COALESCE(tss.submissions_count, 0) AS submissions_count,
                    COALESCE(tss.ok_count, 0) AS ok_count
                FROM teams tm
                JOIN teams_with_members twm ON twm.team_id = tm.id
                LEFT JOIN team_best_scores tbs ON tbs.team_id = tm.id
                LEFT JOIN team_submission_stats tss ON tss.team_id = tm.id
                ORDER BY total_score DESC, ok_count DESC, tm.name ASC;
            """)
        return cur.fetchall()


def build_redirect_url(tournament_id=None, roster_team_id=None):
    """Формирует редирект с сохранением выбранного турнира и выбранной команды состава."""
    params = {}
    if tournament_id:
        params["tournament_id"] = tournament_id
    if roster_team_id:
        params["roster_team_id"] = roster_team_id
    return url_for("index", **params)


@app.route("/", methods=["GET", "POST"])
def index():
    selected_tournament_id = request.args.get("tournament_id", type=int)
    selected_roster_team_id = request.args.get("roster_team_id", type=int)

    conn = get_conn()
    try:
        if request.method == "POST":
            action = request.form.get("action")
            posted_roster_team_id = request.form.get("roster_team_id", type=int) or selected_roster_team_id

            # Добавление нового турнира
            if action == "add_tournament":
                name = request.form["name"].strip()
                date = request.form["date"].strip()
                status = request.form["status"].strip()

                if not name or not date:
                    flash("Укажите название и дату турнира.", "error")
                elif status not in ALLOWED_STATUSES:
                    flash("Некорректный статус турнира.", "error")
                else:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO tournaments (name, date, status)
                            VALUES (%s, %s, %s);
                            """,
                            (name, date, status),
                        )
                    conn.commit()
                    flash("Турнир добавлен.", "ok")

            # Добавление новой команды и автоматический выбор её для работы с составом
            elif action == "add_team":
                name = request.form["name"].strip()
                organization = request.form.get("organization", "").strip() or None

                if not name:
                    flash("Укажите название команды.", "error")
                else:
                    try:
                        with conn.cursor() as cur:
                            cur.execute(
                                """
                                INSERT INTO teams (name, organization)
                                VALUES (%s, %s)
                                RETURNING id;
                                """,
                                (name, organization),
                            )
                            created = cur.fetchone()
                        conn.commit()
                        if created:
                            posted_roster_team_id = created["id"]
                        flash("Команда добавлена.", "ok")
                    except psycopg2.errors.UniqueViolation:
                        conn.rollback()
                        flash("Команда с таким названием уже существует.", "error")

            # Добавление участника в уже выбранную команду
            elif action == "add_participant":
                team_id = request.form.get("team_id", type=int) or posted_roster_team_id
                full_name = request.form["full_name"].strip()

                if not team_id:
                    flash("Сначала выберите команду для работы с составом.", "error")
                elif not full_name:
                    flash("Укажите ФИО участника.", "error")
                else:
                    with conn.cursor() as cur:
                        cur.execute("SELECT id FROM teams WHERE id = %s;", (team_id,))
                        if not cur.fetchone():
                            flash("Выбранная команда не найдена.", "error")
                        else:
                            cur.execute(
                                """
                                INSERT INTO participants (team_id, full_name)
                                VALUES (%s, %s);
                                """,
                                (team_id, full_name),
                            )
                            conn.commit()
                            posted_roster_team_id = team_id
                            flash("Участник добавлен в состав команды.", "ok")

            # Удаление участника из состава команды
            elif action == "delete_participant":
                participant_id = int(request.form["participant_id"])
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM participants WHERE id = %s;", (participant_id,))
                conn.commit()
                flash("Участник удалён из состава команды.", "ok")

            # Добавление задачи (запрещено для завершённых турниров)
            elif action == "add_task":
                tournament_id = int(request.form["tournament_id"])
                title = request.form["title"].strip()
                max_score = int(request.form["max_score"])

                if not title:
                    flash("Укажите название задачи.", "error")
                elif max_score <= 0:
                    flash("Максимальный балл должен быть больше 0.", "error")
                else:
                    with conn.cursor() as cur:
                        cur.execute("SELECT status FROM tournaments WHERE id = %s;", (tournament_id,))
                        tr = cur.fetchone()
                        if not tr:
                            flash("Турнир не найден.", "error")
                        elif tr["status"] == "finished":
                            flash("Нельзя добавлять задачи в завершённый турнир.", "error")
                        else:
                            cur.execute(
                                """
                                INSERT INTO tasks (tournament_id, title, max_score)
                                VALUES (%s, %s, %s);
                                """,
                                (tournament_id, title, max_score),
                            )
                            conn.commit()
                            flash("Задача добавлена.", "ok")

            # Добавление посылки: только в running-турнир; баллы = max_score при OK, иначе 0
            elif action == "add_submission":
                team_id = int(request.form["team_id"])
                task_id = int(request.form["task_id"])
                verdict = request.form["verdict"].strip()

                if verdict not in ALLOWED_VERDICTS:
                    flash("Некорректный вердикт.", "error")
                else:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT tk.max_score, tr.status AS tournament_status
                            FROM tasks tk
                            JOIN tournaments tr ON tr.id = tk.tournament_id
                            WHERE tk.id = %s;
                            """,
                            (task_id,),
                        )
                        task = cur.fetchone()
                        if not task:
                            flash("Задача не найдена.", "error")
                        elif task["tournament_status"] != "running":
                            flash("Отправлять посылки можно только в активные турниры со статусом running.", "error")
                        else:
                            score = task["max_score"] if verdict == "OK" else 0
                            cur.execute(
                                """
                                INSERT INTO submissions (team_id, task_id, verdict, score)
                                VALUES (%s, %s, %s, %s);
                                """,
                                (team_id, task_id, verdict, score),
                            )
                            conn.commit()
                            flash("Посылка успешно добавлена.", "ok")

            return redirect(
                build_redirect_url(
                    tournament_id=selected_tournament_id,
                    roster_team_id=posted_roster_team_id,
                )
            )

        with conn.cursor() as cur:
            cur.execute("SELECT * FROM tournaments ORDER BY date DESC, id DESC;")
            tournaments = cur.fetchall()

            cur.execute("SELECT * FROM teams ORDER BY id ASC;")
            teams = cur.fetchall()

            # Проверяем, существует ли выбранная для управления составом команда
            selected_team = next((tm for tm in teams if tm["id"] == selected_roster_team_id), None)
            if selected_roster_team_id and not selected_team:
                selected_roster_team_id = None

            # Загружаем участников только выбранной команды
            if selected_team:
                cur.execute("""
                    SELECT p.*, tm.name AS team_name
                    FROM participants p
                    JOIN teams tm ON tm.id = p.team_id
                    WHERE p.team_id = %s
                    ORDER BY p.id ASC;
                """, (selected_team["id"],))
                team_participants = cur.fetchall()
            else:
                team_participants = []

            cur.execute("""
                SELECT tk.*, tr.name AS tournament_name, tr.status AS tournament_status
                FROM tasks tk
                JOIN tournaments tr ON tr.id = tk.tournament_id
                ORDER BY tk.id ASC;
            """)
            all_tasks = cur.fetchall()

            running_tasks = [tk for tk in all_tasks if tk["tournament_status"] == "running"]
            active_tournaments = [tr for tr in tournaments if tr["status"] != "finished"]

            if selected_tournament_id:
                cur.execute("""
                    SELECT
                        s.id,
                        s.submitted_at,
                        s.verdict,
                        s.score,
                        tm.name AS team_name,
                        tk.title AS task_title,
                        tk.max_score,
                        tr.name AS tournament_name
                    FROM submissions s
                    JOIN teams tm ON tm.id = s.team_id
                    JOIN tasks tk ON tk.id = s.task_id
                    JOIN tournaments tr ON tr.id = tk.tournament_id
                    WHERE tr.id = %s
                    ORDER BY s.submitted_at DESC, s.id DESC;
                """, (selected_tournament_id,))
            else:
                cur.execute("""
                    SELECT
                        s.id,
                        s.submitted_at,
                        s.verdict,
                        s.score,
                        tm.name AS team_name,
                        tk.title AS task_title,
                        tk.max_score,
                        tr.name AS tournament_name
                    FROM submissions s
                    JOIN teams tm ON tm.id = s.team_id
                    JOIN tasks tk ON tk.id = s.task_id
                    JOIN tournaments tr ON tr.id = tk.tournament_id
                    ORDER BY s.submitted_at DESC, s.id DESC;
                """)
            submissions = cur.fetchall()

        standings = fetch_standings(conn, selected_tournament_id)
        return render_template(
            "index.html",
            tournaments=tournaments,
            active_tournaments=active_tournaments,
            teams=teams,
            selected_team=selected_team,
            selected_roster_team_id=selected_roster_team_id,
            team_participants=team_participants,
            tasks=running_tasks,
            all_tasks=all_tasks,
            submissions=submissions,
            standings=standings,
            selected_tournament_id=selected_tournament_id,
        )
    finally:
        conn.close()


@app.route("/export/xlsx")
def export_xlsx():
    """Выгружает итоговую таблицу команд в файл .xlsx через модуль reports.xlsx_report."""
    selected_tournament_id = request.args.get("tournament_id", type=int)
    conn = get_conn()
    try:
        rows = fetch_standings(conn, selected_tournament_id)
    finally:
        conn.close()

    buf = build_xlsx_report(rows)
    filename = (
        f"tournament_{selected_tournament_id}_standings.xlsx"
        if selected_tournament_id
        else "tournament_standings.xlsx"
    )
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/export/pdf")
def export_pdf():
    """Выгружает итоговую таблицу команд в файл .pdf через модуль reports.pdf_report."""
    selected_tournament_id = request.args.get("tournament_id", type=int)
    conn = get_conn()
    try:
        rows = fetch_standings(conn, selected_tournament_id)
    finally:
        conn.close()

    buf = build_pdf_report(rows, tournament_id=selected_tournament_id)
    filename = (
        f"tournament_{selected_tournament_id}_standings.pdf"
        if selected_tournament_id
        else "tournament_standings.pdf"
    )
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/pdf",
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
