# Urus database SQLite (akaun login, rekod cubaan murid & data dashboard guru)

import csv
import io
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Iterator, Optional

from werkzeug.security import check_password_hash, generate_password_hash

from inference_engine import evaluate_answer
from knowledge_base import get_rule_name

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mathmentor.db")


# buka sambungan SQLite dan pastikan sentiasa ditutup selepas guna
@contextmanager
def get_connection(db_path: str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# bina jadual users & attempts kalau belum wujud, kemudian isi data demo
def init_db(db_path: str = DEFAULT_DB_PATH, seed_demo: bool = True) -> None:
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name     TEXT NOT NULL,
                role          TEXT NOT NULL CHECK (role IN ('student', 'teacher')),
                level         INTEGER NOT NULL DEFAULT 1,
                created_at    TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS attempts (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id      INTEGER NOT NULL,
                level           INTEGER NOT NULL,
                operation       TEXT NOT NULL,
                num_a           INTEGER NOT NULL,
                num_b           INTEGER NOT NULL,
                student_answer  INTEGER NOT NULL,
                correct_answer  INTEGER,
                is_correct      INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
                matched_rule_id TEXT,
                trace_json      TEXT NOT NULL,
                reviewed        INTEGER NOT NULL DEFAULT 0 CHECK (reviewed IN (0, 1)),
                teacher_note    TEXT NOT NULL DEFAULT '',
                created_at      TEXT NOT NULL,
                FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
            );
            """
        )

        if seed_demo:
            count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if count == 0:
                _seed_demo_data(conn)


# masukkan akaun contoh (cikgu & murid) dan rekod cubaan awal untuk demo
def _seed_demo_data(conn: sqlite3.Connection) -> None:
    now = datetime.now()
    created_str = now.strftime("%Y-%m-%d %H:%M:%S")

    demo_users = [
        ("cikgu", "teacher123", "Cikgu Shaifizat", "teacher", 3),
        ("demo", "student123", "Demo Student", "student", 1),
        ("aisyah", "student123", "Aisyah", "student", 2),
        ("daniel", "student123", "Daniel", "student", 1),
        ("hakim", "student123", "Hakim", "student", 3),
        ("meiling", "student123", "Mei Ling", "student", 2),
        ("siti", "student123", "Siti", "student", 3),
    ]

    user_ids: dict[str, int] = {}
    for username, raw_pw, full_name, role, level in demo_users:
        cur = conn.execute(
            """
            INSERT INTO users (username, password_hash, full_name, role, level, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (username, generate_password_hash(raw_pw), full_name, role, level, created_str),
        )
        user_ids[username] = cur.lastrowid

    # rekod contoh disemak guna enjin inferens sebenar supaya statistik tepat
    sample_attempts = [
        ("aisyah", 2, "+", 27, 15, 32),   # lupa carry sa (A1)
        ("aisyah", 2, "+", 38, 26, 54),   # A1
        ("aisyah", 2, "+", 49, 17, 56),   # A1
        ("aisyah", 2, "+", 34, 25, 59),   # betul
        ("aisyah", 2, "+", 52, 19, 71),   # betul
        ("aisyah", 2, "-", 64, 21, 43),   # betul
        ("aisyah", 2, "×", 14, 3, 42),    # betul
        ("aisyah", 2, "÷", 36, 4, 9),     # betul

        ("daniel", 1, "+", 12, 5, 7),     # salah tanda operasi (G1)
        ("daniel", 1, "-", 15, 3, 18),    # G1
        ("daniel", 1, "+", 8, 9, 17),     # betul
        ("daniel", 1, "+", 14, 6, 20),    # betul
        ("daniel", 1, "-", 19, 7, 12),    # betul
        ("daniel", 1, "×", 6, 5, 30),     # betul

        ("hakim", 3, "-", 52, 18, 46),    # terbalik tolak (S1)
        ("hakim", 3, "-", 73, 29, 56),    # S1
        ("hakim", 3, "-", 305, 128, 277), # lupa tolak ratus lepas pinjam (S3)
        ("hakim", 3, "+", 245, 130, 375), # betul
        ("hakim", 3, "÷", 96, 8, 12),     # betul
        ("hakim", 3, "+", 187, 145, 222), # lupa dua-dua carry (A3)

        ("meiling", 2, "×", 27, 3, 61),   # lupa carry darab (M1)
        ("meiling", 2, "×", 36, 4, 24),   # M1
        ("meiling", 2, "+", 45, 28, 73),  # betul
        ("meiling", 2, "-", 78, 34, 44),  # betul
        ("meiling", 2, "×", 15, 4, 60),   # betul

        ("siti", 3, "-", 61, 27, 46),     # S1
        ("siti", 3, "÷", 72, 6, 13),      # lari 1 kumpulan bahagi (D1)
        ("siti", 3, "+", 125, 214, 339),  # betul
        ("siti", 3, "-", 412, 185, 999),  # tak padan rule -> masuk semakan guru
    ]

    for idx, (uname, lvl, op, a, b, ans) in enumerate(sample_attempts):
        res = evaluate_answer(op, a, b, ans)
        ts = (now - timedelta(minutes=(len(sample_attempts) - idx) * 7)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO attempts (
                student_id, level, operation, num_a, num_b,
                student_answer, correct_answer, is_correct,
                matched_rule_id, trace_json, reviewed, teacher_note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?)
            """,
            (
                user_ids[uname],
                lvl,
                op,
                a,
                b,
                ans,
                res["correct_answer"],
                1 if res["is_correct"] else 0,
                res["matched_rule"]["id"] if res["matched_rule"] else None,
                json.dumps(res["trace"]),
                ts,
            ),
        )


# semak username dan password masa login
def authenticate_user(username: str, password: str, db_path: str = DEFAULT_DB_PATH) -> Optional[dict]:
    clean_user = username.strip().lower()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE LOWER(username) = ?", (clean_user,)
        ).fetchone()
        if not row or not check_password_hash(row["password_hash"], password):
            return None
        return _user_row_to_dict(row)


# daftar akaun murid baru dalam jadual users
def register_student(
    username: str,
    password: str,
    full_name: str,
    level: int = 1,
    db_path: str = DEFAULT_DB_PATH,
) -> tuple[Optional[dict], Optional[str]]:
    clean_user = username.strip().lower()
    clean_name = full_name.strip()
    if len(clean_user) < 3:
        return None, "Username must be at least 3 characters."
    if len(password) < 4:
        return None, "Password must be at least 4 characters."
    if not clean_name:
        return None, "Please enter your name."

    level = max(1, min(3, int(level)))
    created_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        with get_connection(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO users (username, password_hash, full_name, role, level, created_at)
                VALUES (?, ?, ?, 'student', ?, ?)
                """,
                (clean_user, generate_password_hash(password), clean_name, level, created_str),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
            return _user_row_to_dict(row), None
    except sqlite3.IntegrityError:
        return None, "That username is already taken. Try another one!"


def get_user_by_id(user_id: int, db_path: str = DEFAULT_DB_PATH) -> Optional[dict]:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _user_row_to_dict(row) if row else None


def _user_row_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "level": row["level"],
    }


# simpan setiap cubaan murid ke dalam jadual attempts
def log_attempt(
    student_id: int,
    level: int,
    op: str,
    a: int,
    b: int,
    student_ans: int,
    eval_result: dict,
    db_path: str = DEFAULT_DB_PATH,
) -> int:
    created_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    matched_id = eval_result["matched_rule"]["id"] if eval_result["matched_rule"] else None

    with get_connection(db_path) as conn:
        conn.execute("UPDATE users SET level = ? WHERE id = ?", (int(level), student_id))
        cur = conn.execute(
            """
            INSERT INTO attempts (
                student_id, level, operation, num_a, num_b,
                student_answer, correct_answer, is_correct,
                matched_rule_id, trace_json, reviewed, teacher_note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '', ?)
            """,
            (
                student_id,
                int(level),
                op,
                a,
                b,
                student_ans,
                eval_result["correct_answer"],
                1 if eval_result["is_correct"] else 0,
                matched_id,
                json.dumps(eval_result["trace"]),
                created_str,
            ),
        )
        return cur.lastrowid


# kira jumlah soalan dicuba, jawapan betul (bintang), dan streak semasa
def get_student_stats(student_id: int, db_path: str = DEFAULT_DB_PATH) -> dict:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT is_correct FROM attempts WHERE student_id = ? ORDER BY id DESC",
            (student_id,),
        ).fetchall()

    tried = len(rows)
    right = sum(r["is_correct"] for r in rows)
    streak = 0
    for r in rows:
        if r["is_correct"] == 1:
            streak += 1
        else:
            break

    return {"tried": tried, "right": right, "streak": streak}


# ambil 5 cubaan terkini murid untuk paparan sejarah ringkas
def get_recent_attempts(student_id: int, limit: int = 5, db_path: str = DEFAULT_DB_PATH) -> list[dict]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, operation, num_a, num_b, student_answer, correct_answer,
                   is_correct, matched_rule_id, created_at
            FROM attempts
            WHERE student_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (student_id, limit),
        ).fetchall()

    return [
        {
            "id": r["id"],
            "question": f"{r['num_a']} {r['operation']} {r['num_b']}",
            "student_answer": r["student_answer"],
            "correct_answer": r["correct_answer"],
            "is_correct": bool(r["is_correct"]),
            "rule_id": r["matched_rule_id"],
            "rule_name": get_rule_name(r["matched_rule_id"]) if r["matched_rule_id"] else None,
            "time": r["created_at"][11:16] if len(r["created_at"]) >= 16 else r["created_at"],
        }
        for r in rows
    ]


# kumpul semua statistik kelas, carta kesilapan, & senarai semakan untuk dashboard guru
def get_teacher_dashboard_data(db_path: str = DEFAULT_DB_PATH) -> dict:
    with get_connection(db_path) as conn:
        # ringkasan keseluruhan kelas
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS tried,
                COALESCE(SUM(is_correct), 0) AS right,
                SUM(CASE WHEN is_correct = 0 AND matched_rule_id IS NOT NULL THEN 1 ELSE 0 END) AS explained,
                SUM(CASE WHEN is_correct = 0 AND matched_rule_id IS NULL AND reviewed = 0 THEN 1 ELSE 0 END) AS to_review
            FROM attempts
            """
        ).fetchone()

        tried = totals["tried"] or 0
        right = totals["right"] or 0
        explained = totals["explained"] or 0
        to_review = totals["to_review"] or 0
        accuracy = round((right / tried) * 100) if tried else 0

        # kekerapan kesilapan ikut ID rule
        rule_rows = conn.execute(
            """
            SELECT matched_rule_id AS rule_id, COUNT(*) AS cnt
            FROM attempts
            WHERE is_correct = 0 AND matched_rule_id IS NOT NULL
            GROUP BY matched_rule_id
            ORDER BY cnt DESC, rule_id ASC
            """
        ).fetchall()
        mistake_bars = [
            {
                "rule_id": r["rule_id"],
                "name": get_rule_name(r["rule_id"]),
                "count": r["cnt"],
            }
            for r in rule_rows
        ]

        # ketepatan jawapan ikut operasi (+, -, ×, ÷)
        op_rows = conn.execute(
            """
            SELECT operation, COUNT(*) AS tried, COALESCE(SUM(is_correct), 0) AS right
            FROM attempts
            GROUP BY operation
            """
        ).fetchall()
        op_lookup = {r["operation"]: (r["tried"], r["right"]) for r in op_rows}
        op_labels = {"+": "Addition (+)", "-": "Subtraction (−)", "×": "Multiplication (×)", "÷": "Division (÷)"}
        operation_accuracy = []
        for sym in ("+", "-", "×", "÷"):
            o_tried, o_right = op_lookup.get(sym, (0, 0))
            o_acc = round((o_right / o_tried) * 100) if o_tried else 0
            operation_accuracy.append(
                {
                    "op": sym,
                    "label": op_labels[sym],
                    "tried": o_tried,
                    "right": o_right,
                    "accuracy": o_acc,
                }
            )

        # prestasi setiap murid
        student_rows = conn.execute(
            """
            SELECT
                u.id,
                u.full_name,
                u.username,
                u.level,
                COUNT(a.id) AS tried,
                COALESCE(SUM(a.is_correct), 0) AS right
            FROM users u
            LEFT JOIN attempts a ON a.student_id = u.id
            WHERE u.role = 'student'
            GROUP BY u.id
            ORDER BY tried DESC, u.full_name ASC
            """
        ).fetchall()

        class_progress = []
        for s in student_rows:
            top_rule = conn.execute(
                """
                SELECT matched_rule_id, COUNT(*) AS cnt
                FROM attempts
                WHERE student_id = ? AND is_correct = 0 AND matched_rule_id IS NOT NULL
                GROUP BY matched_rule_id
                ORDER BY cnt DESC
                LIMIT 1
                """,
                (s["id"],),
            ).fetchone()
            class_progress.append(
                {
                    "id": s["id"],
                    "full_name": s["full_name"],
                    "username": s["username"],
                    "level": s["level"],
                    "tried": s["tried"],
                    "right": s["right"],
                    "top_mistake": get_rule_name(top_rule["matched_rule_id"]) if top_rule else "None yet",
                }
            )

        # senarai jawapan salah yang tak padan mana-mana rule
        unknown_rows = conn.execute(
            """
            SELECT
                a.id,
                u.full_name AS student_name,
                a.operation,
                a.num_a,
                a.num_b,
                a.student_answer,
                a.correct_answer,
                a.reviewed,
                a.teacher_note,
                a.created_at
            FROM attempts a
            JOIN users u ON u.id = a.student_id
            WHERE a.is_correct = 0 AND a.matched_rule_id IS NULL
            ORDER BY a.reviewed ASC, a.id DESC
            LIMIT 30
            """
        ).fetchall()
        unknown_log = [
            {
                "id": r["id"],
                "student_name": r["student_name"],
                "question": f"{r['num_a']} {r['operation']} {r['num_b']}",
                "student_answer": r["student_answer"],
                "correct_answer": r["correct_answer"],
                "reviewed": bool(r["reviewed"]),
                "teacher_note": r["teacher_note"],
                "time": r["created_at"][11:16] if len(r["created_at"]) >= 16 else r["created_at"],
                "created_at": r["created_at"],
            }
            for r in unknown_rows
        ]

        # trace inferens paling terbaru
        latest = conn.execute(
            """
            SELECT a.num_a, a.operation, a.num_b, a.student_answer, a.trace_json,
                   u.full_name AS student_name, a.created_at
            FROM attempts a
            JOIN users u ON u.id = a.student_id
            ORDER BY a.id DESC
            LIMIT 1
            """
        ).fetchone()
        latest_trace = None
        if latest:
            latest_trace = {
                "student_name": latest["student_name"],
                "question": f"{latest['num_a']} {latest['operation']} {latest['num_b']}",
                "student_answer": latest["student_answer"],
                "created_at": latest["created_at"],
                "steps": json.loads(latest["trace_json"]),
            }

    return {
        "summary": {
            "tried": tried,
            "right": right,
            "accuracy": accuracy,
            "explained": explained,
            "to_review": to_review,
        },
        "mistake_bars": mistake_bars,
        "operation_accuracy": operation_accuracy,
        "class_progress": class_progress,
        "unknown_log": unknown_log,
        "latest_trace": latest_trace,
    }


# eksport semua rekod cubaan murid ke format CSV
def export_attempts_csv(db_path: str = DEFAULT_DB_PATH) -> str:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                a.created_at,
                u.full_name,
                u.username,
                a.level,
                a.num_a,
                a.operation,
                a.num_b,
                a.student_answer,
                a.correct_answer,
                a.is_correct,
                a.matched_rule_id,
                a.reviewed,
                a.teacher_note
            FROM attempts a
            JOIN users u ON u.id = a.student_id
            ORDER BY a.id DESC
            """
        ).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Timestamp",
        "Student Name",
        "Username",
        "Level",
        "Question",
        "Student Answer",
        "Correct Answer",
        "Outcome",
        "Rule ID",
        "Rule Name",
        "Reviewed",
        "Teacher Note",
    ])
    for r in rows:
        outcome = "Correct" if r["is_correct"] else ("Diagnosed" if r["matched_rule_id"] else "Unknown")
        writer.writerow([
            r["created_at"],
            r["full_name"],
            r["username"],
            r["level"],
            f"{r['num_a']} {r['operation']} {r['num_b']}",
            r["student_answer"],
            "Undefined" if r["correct_answer"] is None else r["correct_answer"],
            outcome,
            r["matched_rule_id"] or "",
            get_rule_name(r["matched_rule_id"]) if r["matched_rule_id"] else "",
            "Yes" if r["reviewed"] else "No",
            r["teacher_note"],
        ])
    return buf.getvalue()


# tandakan corak tidak diketahui sebagai sudah disemak oleh guru
def mark_attempt_reviewed(attempt_id: int, note: str = "", db_path: str = DEFAULT_DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE attempts
            SET reviewed = 1, teacher_note = ?
            WHERE id = ? AND is_correct = 0 AND matched_rule_id IS NULL
            """,
            (note.strip(), attempt_id),
        )
        return cur.rowcount > 0


# tutup sebahagian password_hash supaya selamat dipaparkan dalam jadual
def _mask_password_hash(pw_hash: str) -> str:
    if "$" in pw_hash:
        scheme = pw_hash.split("$", 1)[0]
        return f"{scheme}$•••• (hashed)"
    return "•••• (hashed)"


# ambil kandungan jadual users & attempts untuk paparan Database Viewer guru
def get_database_tables_snapshot(
    db_path: str = DEFAULT_DB_PATH, attempts_limit: int = 100
) -> dict:
    with get_connection(db_path) as conn:
        user_rows = conn.execute(
            """
            SELECT id, username, password_hash, full_name, role, level, created_at
            FROM users
            ORDER BY id ASC
            """
        ).fetchall()

        attempts_total = conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]

        attempt_rows = conn.execute(
            """
            SELECT
                a.id,
                a.student_id,
                u.username AS student_username,
                u.full_name AS student_name,
                a.level,
                a.operation,
                a.num_a,
                a.num_b,
                a.student_answer,
                a.correct_answer,
                a.is_correct,
                a.matched_rule_id,
                a.reviewed,
                a.teacher_note,
                a.created_at
            FROM attempts a
            JOIN users u ON u.id = a.student_id
            ORDER BY a.id DESC
            LIMIT ?
            """,
            (attempts_limit,),
        ).fetchall()

    users_list = [
        {
            "id": r["id"],
            "username": r["username"],
            "full_name": r["full_name"],
            "role": r["role"],
            "level": r["level"],
            "password_preview": _mask_password_hash(r["password_hash"]),
            "created_at": r["created_at"],
        }
        for r in user_rows
    ]

    attempts_list = [
        {
            "id": r["id"],
            "student_id": r["student_id"],
            "student_username": r["student_username"],
            "student_name": r["student_name"],
            "level": r["level"],
            "operation": r["operation"],
            "num_a": r["num_a"],
            "num_b": r["num_b"],
            "question": f"{r['num_a']} {r['operation']} {r['num_b']}",
            "student_answer": r["student_answer"],
            "correct_answer": r["correct_answer"],
            "is_correct": bool(r["is_correct"]),
            "matched_rule_id": r["matched_rule_id"],
            "rule_name": get_rule_name(r["matched_rule_id"]) if r["matched_rule_id"] else "",
            "reviewed": bool(r["reviewed"]),
            "teacher_note": r["teacher_note"],
            "created_at": r["created_at"],
        }
        for r in attempt_rows
    ]

    return {
        "db_file": os.path.basename(db_path),
        "users": {
            "total": len(users_list),
            "rows": users_list,
            "primary_key": "id",
            "foreign_key": None,
            "description": "Stores student and teacher login accounts with hashed passwords.",
        },
        "attempts": {
            "total": attempts_total,
            "showing": len(attempts_list),
            "rows": attempts_list,
            "primary_key": "id",
            "foreign_key": "student_id -> users.id",
            "description": "Stores every student submission, diagnosed rule ID, and teacher review status.",
        },
    }
