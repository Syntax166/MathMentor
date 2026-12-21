# Server utama Flask untuk sistem pakar MathMentor (ISP543)

import os
from flask import Flask, Response, jsonify, render_template, request, session

from database import (
    DEFAULT_DB_PATH,
    authenticate_user,
    export_attempts_csv,
    get_database_tables_snapshot,
    get_recent_attempts,
    get_student_stats,
    get_teacher_dashboard_data,
    get_user_by_id,
    init_db,
    log_attempt,
    mark_attempt_reviewed,
    register_student,
)
from inference_engine import evaluate_answer, generate_question
from knowledge_base import list_rules_metadata


def create_app(db_path: str = DEFAULT_DB_PATH, seed_demo: bool = True) -> Flask:
    app = Flask(__name__)
    app.secret_key = os.environ.get("MATHMENTOR_SECRET_KEY", "mathmentor-isp543-local-dev-key")
    app.config["DB_PATH"] = db_path

    # mula database SQLite masa server hidup
    init_db(db_path=db_path, seed_demo=seed_demo)

    # dapatkan maklumat user yang sedang login
    def current_user():
        uid = session.get("user_id")
        if not uid:
            return None
        return get_user_by_id(uid, db_path=app.config["DB_PATH"])

    # halaman utama
    @app.get("/")
    def index():
        return render_template("index.html")

    # semak sesi login semasa
    @app.get("/api/me")
    def api_me():
        user = current_user()
        if not user:
            return jsonify({"authenticated": False, "user": None, "stats": None, "recent": []})
        stats = get_student_stats(user["id"], db_path=app.config["DB_PATH"])
        recent = get_recent_attempts(user["id"], limit=5, db_path=app.config["DB_PATH"])
        return jsonify({"authenticated": True, "user": user, "stats": stats, "recent": recent})

    # login murid atau guru
    @app.post("/api/login")
    def api_login():
        data = request.get_json(silent=True) or {}
        username = str(data.get("username", "")).strip()
        password = str(data.get("password", ""))
        user = authenticate_user(username, password, db_path=app.config["DB_PATH"])
        if not user:
            return jsonify({"error": "Invalid username or password. Please try again."}), 401

        session["user_id"] = user["id"]
        stats = get_student_stats(user["id"], db_path=app.config["DB_PATH"])
        recent = get_recent_attempts(user["id"], limit=5, db_path=app.config["DB_PATH"])
        return jsonify({"user": user, "stats": stats, "recent": recent})

    # daftar akaun murid baru
    @app.post("/api/register")
    def api_register():
        data = request.get_json(silent=True) or {}
        username = str(data.get("username", ""))
        password = str(data.get("password", ""))
        full_name = str(data.get("full_name", ""))
        level = data.get("level", 1)

        user, err = register_student(
            username=username,
            password=password,
            full_name=full_name,
            level=level,
            db_path=app.config["DB_PATH"],
        )
        if err:
            return jsonify({"error": err}), 400

        session["user_id"] = user["id"]
        stats = get_student_stats(user["id"], db_path=app.config["DB_PATH"])
        recent = get_recent_attempts(user["id"], limit=5, db_path=app.config["DB_PATH"])
        return jsonify({"user": user, "stats": stats, "recent": recent}), 201

    # keluar sesi (logout)
    @app.post("/api/logout")
    def api_logout():
        session.clear()
        return jsonify({"ok": True})

    # senarai semua rule dari knowledge base
    @app.get("/api/rules")
    def api_rules():
        return jsonify({"rules": list_rules_metadata()})

    # jana soalan latihan baru
    @app.post("/api/question")
    def api_question():
        data = request.get_json(silent=True) or {}
        op = str(data.get("op", "+"))
        level = int(data.get("level", 1))
        force_mistake = bool(data.get("force_mistake", False))

        if op not in ("+", "-", "×", "÷"):
            return jsonify({"error": "Unsupported operation."}), 400

        question = generate_question(op=op, level=level, force_mistake=force_mistake)
        return jsonify(question)

    # semak jawapan murid guna enjin inferens dan simpan rekod dalam SQLite
    @app.post("/api/check")
    def api_check():
        user = current_user()
        if not user:
            return jsonify({"error": "Please log in first to submit answers."}), 401

        data = request.get_json(silent=True) or {}
        op = str(data.get("op", "+"))
        if op not in ("+", "-", "×", "÷"):
            return jsonify({"error": "Unsupported operation."}), 400

        try:
            a = int(data["a"])
            b = int(data["b"])
            student_ans = int(data["student_answer"])
            level = int(data.get("level", user["level"]))
        except (KeyError, TypeError, ValueError):
            return jsonify({"error": "Please enter valid whole numbers."}), 400

        # halang bahagi berbaki supaya soalan bahagi tepat (kecuali bahagi 0 untuk uji Z1)
        if op == "÷" and b != 0 and (a % b) != 0:
            rem = a % b
            nearest = b * (a // b)
            return jsonify({
                "error": (
                    f"{a} ÷ {b} leaves a remainder of {rem}. "
                    f"Use numbers that divide evenly (such as {nearest} ÷ {b}), "
                    f"or set divisor to 0 to test Rule Z1."
                )
            }), 400

        workings = data.get("workings")
        if workings is not None and not isinstance(workings, dict):
            workings = None

        result = evaluate_answer(op=op, a=a, b=b, student_ans=student_ans, workings=workings)

        attempt_id = log_attempt(
            student_id=user["id"],
            level=level,
            op=op,
            a=a,
            b=b,
            student_ans=student_ans,
            eval_result=result,
            db_path=app.config["DB_PATH"],
        )
        stats = get_student_stats(user["id"], db_path=app.config["DB_PATH"])
        recent = get_recent_attempts(user["id"], limit=5, db_path=app.config["DB_PATH"])

        return jsonify({
            "attempt_id": attempt_id,
            "result": result,
            "stats": stats,
            "recent": recent,
        })

    # data dashboard untuk akaun guru sahaja
    @app.get("/api/teacher/dashboard")
    def api_teacher_dashboard():
        user = current_user()
        if not user:
            return jsonify({"error": "Please log in as a teacher to view the dashboard."}), 401
        if user["role"] != "teacher":
            return jsonify({"error": "Teacher account required to access the Teacher Dashboard."}), 403

        data = get_teacher_dashboard_data(db_path=app.config["DB_PATH"])
        return jsonify(data)

    # tanda jawapan tak padan rule sebagai sudah disemak guru
    @app.post("/api/teacher/review/<int:attempt_id>")
    def api_teacher_review(attempt_id: int):
        user = current_user()
        if not user:
            return jsonify({"error": "Please log in first."}), 401
        if user["role"] != "teacher":
            return jsonify({"error": "Teacher account required."}), 403

        data = request.get_json(silent=True) or {}
        note = str(data.get("note", ""))
        updated = mark_attempt_reviewed(
            attempt_id=attempt_id, note=note, db_path=app.config["DB_PATH"]
        )
        if not updated:
            return jsonify({"error": "Attempt not found or not an unknown pattern."}), 404
        return jsonify({"ok": True})

    # muat turun laporan kelas dalam format CSV
    @app.get("/api/teacher/export.csv")
    def api_teacher_export_csv():
        user = current_user()
        if not user:
            return jsonify({"error": "Please log in as a teacher to export records."}), 401
        if user["role"] != "teacher":
            return jsonify({"error": "Teacher account required."}), 403

        csv_text = export_attempts_csv(db_path=app.config["DB_PATH"])
        return Response(
            csv_text,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=mathmentor_class_report.csv"},
        )

    # papar kandungan jadual database SQLite untuk guru sahaja
    @app.get("/api/teacher/database")
    def api_teacher_database():
        user = current_user()
        if not user:
            return jsonify({"error": "Please log in as a teacher to view the database."}), 401
        if user["role"] != "teacher":
            return jsonify({"error": "Teacher account required to view the database."}), 403

        snapshot = get_database_tables_snapshot(db_path=app.config["DB_PATH"])
        return jsonify(snapshot)

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    print(f"MathMentor Expert System running at http://localhost:{port}")
    app.run(host="127.0.0.1", port=port, debug=debug)
