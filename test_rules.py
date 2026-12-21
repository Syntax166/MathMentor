# Skrip ujian automatik untuk semak 14 rule, login, SQLite dan API Flask

import os
import tempfile
import unittest

from app import create_app
from inference_engine import build_step_by_step, evaluate_answer


class TestExpertSystemRules(unittest.TestCase):
    # uji jawapan betul untuk 4 operasi
    def test_correct_answers(self):
        for op, a, b, ans in [("+", 27, 15, 42), ("-", 52, 18, 34), ("×", 27, 3, 81), ("÷", 72, 6, 12)]:
            res = evaluate_answer(op, a, b, ans)
            self.assertTrue(res["is_correct"], f"Expected correct for {a} {op} {b} = {ans}")
            self.assertIsNone(res["matched_rule"])

    def test_rule_Z1_division_by_zero(self):
        res = evaluate_answer("÷", 24, 0, 0)
        self.assertFalse(res["is_correct"])
        self.assertEqual(res["matched_rule"]["id"], "Z1")

    def test_rule_Z2_zero_multiplication(self):
        res = evaluate_answer("×", 7, 0, 7)
        self.assertEqual(res["matched_rule"]["id"], "Z2")

    def test_rule_Z3_zero_divided(self):
        res = evaluate_answer("÷", 0, 5, 5)
        self.assertEqual(res["matched_rule"]["id"], "Z3")

    def test_rule_A1_forgot_ones_carry(self):
        res = evaluate_answer("+", 27, 15, 32)
        self.assertEqual(res["matched_rule"]["id"], "A1")

    # uji A1 bila murid tulis carry 1 tapi lupa tambah
    def test_rule_A1_with_carry_box_written_but_not_added(self):
        res = evaluate_answer("+", 27, 15, 32, workings={"carries": {"1": "1"}, "crossed": []})
        self.assertEqual(res["matched_rule"]["id"], "A1")
        self.assertIn("Good job writing the carry", res["feedback_html"])
        self.assertTrue(any(step["code"] == "Workings" for step in res["trace"]))
        self.assertEqual(res["base10"]["regroup"]["mode"], "carry_ones")
        self.assertEqual(res["base10"]["highlight"]["carried_tens"], 1)
        self.assertEqual(res["base10"]["expanded"], "40 + 2 = 42")

    # uji C1 bila murid tulis nombor carry yang salah (tulis 2 jadi 52)
    def test_rule_C1_wrong_carry_digit_written(self):
        res = evaluate_answer("+", 27, 15, 52, workings={"carries": {"1": "2"}, "crossed": []})
        self.assertEqual(res["matched_rule"]["id"], "C1")
        self.assertIn("You wrote <b>2</b>", res["feedback_html"])

    def test_rule_S2_without_crossout_mentions_crossing_out(self):
        res = evaluate_answer("-", 52, 18, 44, workings={"carries": {}, "crossed": []})
        self.assertEqual(res["matched_rule"]["id"], "S2")
        self.assertIn("didn’t cross out", res["feedback_html"])

    # jawapan betul tetap diterima walaupun kotak carry dibiarkan kosong
    def test_correct_answer_still_passes_without_carry_boxes(self):
        res = evaluate_answer("+", 27, 15, 42, workings={"carries": {}, "crossed": []})
        self.assertTrue(res["is_correct"])

    def test_rule_A2_forgot_tens_carry(self):
        res = evaluate_answer("+", 172, 154, 226)
        self.assertEqual(res["matched_rule"]["id"], "A2")

    def test_rule_A3_forgot_both_carries(self):
        res = evaluate_answer("+", 187, 145, 222)
        self.assertEqual(res["matched_rule"]["id"], "A3")

    def test_rule_S1_smaller_from_larger(self):
        res = evaluate_answer("-", 52, 18, 46)
        self.assertEqual(res["matched_rule"]["id"], "S1")

    def test_rule_S2_forgot_reduce_tens(self):
        res = evaluate_answer("-", 52, 18, 44)
        self.assertEqual(res["matched_rule"]["id"], "S2")

    def test_rule_S3_forgot_reduce_hundreds_across_zero(self):
        res = evaluate_answer("-", 305, 128, 277)
        self.assertEqual(res["matched_rule"]["id"], "S3")

    def test_rule_M1_forgot_mult_carry(self):
        res = evaluate_answer("×", 27, 3, 61)
        self.assertEqual(res["matched_rule"]["id"], "M1")

    def test_rule_D1_off_by_one_group(self):
        res = evaluate_answer("÷", 72, 6, 13)
        self.assertEqual(res["matched_rule"]["id"], "D1")

    def test_rule_P1_column_alignment(self):
        # tambah: 24 + 5 dikira macam 24 + 50 = 74
        res_add = evaluate_answer("+", 24, 5, 74)
        self.assertEqual(res_add["matched_rule"]["id"], "P1")
        self.assertEqual(res_add["base10"]["regroup"]["mode"], "align_ones")
        # tolak: 47 - 3 dikira macam 47 - 30 = 17
        res_sub = evaluate_answer("-", 47, 3, 17)
        self.assertEqual(res_sub["matched_rule"]["id"], "P1")
        # tambah 3 digit + 1 digit: 124 + 5 dikira macam 124 + 500 = 624
        res_hun = evaluate_answer("+", 124, 5, 624)
        self.assertEqual(res_hun["matched_rule"]["id"], "P1")

    def test_rule_G1_wrong_operation(self):
        res = evaluate_answer("+", 12, 5, 7)
        self.assertEqual(res["matched_rule"]["id"], "G1")

    def test_unknown_pattern_fallback(self):
        res = evaluate_answer("+", 27, 15, 999)
        self.assertFalse(res["is_correct"])
        self.assertIsNone(res["matched_rule"])
        self.assertEqual(res["feedback_kind"], "review")
        self.assertTrue(len(res["steps"]) >= 2)

    # uji janaan langkah kiraan satu per satu
    def test_step_by_step_worked_solutions(self):
        add_steps = build_step_by_step("+", 27, 15)
        self.assertTrue(any("carry 1" in s for s in add_steps))
        self.assertIn("42", add_steps[-1])

        sub_steps = build_step_by_step("-", 305, 128)
        self.assertTrue(any("becomes 9" in s for s in sub_steps))
        self.assertIn("177", sub_steps[-1])

        mul_steps = build_step_by_step("×", 27, 3)
        self.assertTrue(any("carry 2" in s for s in mul_steps))
        self.assertIn("81", mul_steps[-1])

        div_steps = build_step_by_step("÷", 72, 6)
        self.assertIn("12", div_steps[-1])
        div0_steps = build_step_by_step("÷", 24, 0)
        self.assertTrue(any("undefined" in s.lower() for s in div0_steps))


class TestFlaskAndSQLiteFlow(unittest.TestCase):
    # guna fail database sementara untuk setiap ujian
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.app = create_app(db_path=self.db_path, seed_demo=True)
        self.client = self.app.test_client()

    def tearDown(self):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_end_to_end_student_and_teacher_workflow(self):
        # daftar murid baru
        r = self.client.post(
            "/api/register",
            json={"full_name": "Irfan Test", "username": "irfan_test", "password": "secret", "level": 2},
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.get_json()["user"]["role"], "student")

        # hantar cubaan salah (A1) dan cubaan tak padan rule (999)
        r1 = self.client.post(
            "/api/check",
            json={
                "op": "+",
                "level": 2,
                "a": 27,
                "b": 15,
                "student_answer": 32,
                "workings": {"carries": {"1": "1"}, "crossed": []},
            },
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.get_json()["result"]["matched_rule"]["id"], "A1")
        self.assertIn("Good job writing the carry", r1.get_json()["result"]["feedback_html"])

        r2 = self.client.post("/api/check", json={"op": "+", "level": 2, "a": 27, "b": 15, "student_answer": 999})
        self.assertEqual(r2.status_code, 200)
        r2_json = r2.get_json()
        unknown_attempt_id = r2_json["attempt_id"]
        self.assertIsNone(r2_json["result"]["matched_rule"])
        self.assertEqual(len(r2_json["recent"]), 2)

        # bahagi berbaki patut ditolak dengan mesej baki
        r_rem = self.client.post("/api/check", json={"op": "÷", "level": 1, "a": 25, "b": 4, "student_answer": 6})
        self.assertEqual(r_rem.status_code, 400)
        self.assertIn("remainder of 1", r_rem.get_json()["error"])

        # murid tak boleh akses dashboard guru, eksport CSV atau database viewer
        r_forbid = self.client.get("/api/teacher/dashboard")
        self.assertEqual(r_forbid.status_code, 403)
        r_csv_forbid = self.client.get("/api/teacher/export.csv")
        self.assertEqual(r_csv_forbid.status_code, 403)
        r_db_forbid = self.client.get("/api/teacher/database")
        self.assertEqual(r_db_forbid.status_code, 403)

        # login sebagai guru dan semak dashboard + CSV
        r_login = self.client.post("/api/login", json={"username": "cikgu", "password": "teacher123"})
        self.assertEqual(r_login.status_code, 200)

        r_dash = self.client.get("/api/teacher/dashboard")
        self.assertEqual(r_dash.status_code, 200)
        dash = r_dash.get_json()
        unknown_ids = [item["id"] for item in dash["unknown_log"]]
        self.assertIn(unknown_attempt_id, unknown_ids)
        self.assertEqual(len(dash["operation_accuracy"]), 4)

        r_csv = self.client.get("/api/teacher/export.csv")
        self.assertEqual(r_csv.status_code, 200)
        self.assertIn("text/csv", r_csv.content_type)
        csv_body = r_csv.get_data(as_text=True)
        self.assertIn("Student Name,Username,Level", csv_body)
        self.assertIn("Irfan Test", csv_body)

        # guru boleh lihat jadual users & attempts dari Database Viewer
        r_db = self.client.get("/api/teacher/database")
        self.assertEqual(r_db.status_code, 200)
        db_snap = r_db.get_json()
        self.assertGreaterEqual(db_snap["users"]["total"], 2)
        self.assertGreaterEqual(db_snap["attempts"]["total"], 2)
        self.assertIn("hashed", db_snap["users"]["rows"][0]["password_preview"])
        self.assertEqual(db_snap["attempts"]["foreign_key"], "student_id -> users.id")

        # guru tandakan cubaan tak diketahui sebagai sudah disemak
        r_rev = self.client.post(
            f"/api/teacher/review/{unknown_attempt_id}",
            json={"note": "Checked with student in class"},
        )
        self.assertEqual(r_rev.status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
