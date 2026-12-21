# Enjin inferens (forward chaining) untuk semak jawapan, bina langkah kiraan & blok asas-10

import random
from typing import Any, Optional

from knowledge_base import (
    RULES,
    calc_correct,
    col_abs_sub,
    digits_lsb,
    has_ones_carry,
    no_carry_mult,
)

COL_NAMES = {0: "Ones", 1: "Tens", 2: "Hundreds", 3: "Thousands", 4: "Ten Thousands"}


# bina data blok asas-10 dan visual regrouping ikut jenis kesilapan
def build_base10(
    value: Optional[int],
    op: Optional[str] = None,
    a: Optional[int] = None,
    b: Optional[int] = None,
    rule_id: Optional[str] = None,
) -> Optional[dict]:
    if value is None or value < 0 or value > 999:
        return None
    hundreds = value // 100
    tens = (value // 10) % 10
    ones = value % 10

    parts = []
    expanded_terms = []
    if hundreds:
        parts.append(f"{hundreds} {'hundreds' if hundreds > 1 else 'hundred'}")
        expanded_terms.append(str(hundreds * 100))
    if tens:
        parts.append(f"{tens} {'tens' if tens > 1 else 'ten'}")
        expanded_terms.append(str(tens * 10))
    if ones:
        parts.append(f"{ones} {'ones' if ones > 1 else 'one'}")
        expanded_terms.append(str(ones))

    if parts:
        caption = f"The right answer is {value}: {', '.join(parts)}."
        expanded = f"{' + '.join(expanded_terms)} = {value}" if len(expanded_terms) > 1 else str(value)
    else:
        caption = "The right answer is 0: zero blocks."
        expanded = "0"

    # blok mana nak highlight sebagai carry atau pinjam
    highlight = {
        "carried_tens": 1 if rule_id in ("A1", "A3", "C1") and tens >= 1 else 0,
        "carried_hundreds": 1 if rule_id in ("A2", "A3") and hundreds >= 1 else 0,
        "ghost_tens": 1 if rule_id == "S2" else 0,
        "ghost_hundreds": 1 if rule_id == "S3" else 0,
    }

    # pilih rajah regrouping ikut rule yang trigger
    regroup = None
    if rule_id and a is not None and b is not None:
        if rule_id in ("A1", "C1"):
            o_sum = (a % 10) + (b % 10)
            regroup = {
                "mode": "carry_ones",
                "title": "Regrouping: 10 Ones → 1 Carried Ten",
                "left_label": f"{a % 10} + {b % 10} = {o_sum} ones",
                "right_label": f"1 carried Ten + {o_sum % 10} ones left",
                "leftover": o_sum % 10,
            }
        elif rule_id == "A2":
            carry_in = 1 if (a % 10) + (b % 10) >= 10 else 0
            t_sum = ((a // 10) % 10) + ((b // 10) % 10) + carry_in
            regroup = {
                "mode": "carry_tens",
                "title": "Regrouping: 10 Tens → 1 Carried Hundred",
                "left_label": f"{t_sum} tens",
                "right_label": f"1 carried Hundred + {t_sum % 10} tens left",
                "leftover": t_sum % 10,
            }
        elif rule_id == "A3":
            o_sum = (a % 10) + (b % 10)
            t_sum = ((a // 10) % 10) + ((b // 10) % 10) + 1
            regroup = {
                "mode": "carry_both",
                "title": "Double Regrouping: Ones → Tens → Hundreds",
                "left_label": f"Ones: {o_sum} → +1 Ten, {o_sum % 10} ones",
                "right_label": f"Tens: {t_sum} → +1 Hundred, {t_sum % 10} tens",
                "leftover": o_sum % 10,
            }
        elif rule_id in ("S1", "S2"):
            t_orig = (a // 10) % 10
            o_orig = a % 10
            regroup = {
                "mode": "borrow_tens",
                "title": "Borrowing: Break 1 Ten → 10 Ones",
                "left_label": f"Take 1 Ten ({t_orig} → {max(0, t_orig - 1)} tens left)",
                "right_label": f"Add 10 Ones ({o_orig} → {o_orig + 10} ones)",
                "leftover": o_orig,
            }
        elif rule_id == "S3":
            h_orig = a // 100
            regroup = {
                "mode": "borrow_hundreds",
                "title": "Borrowing: Break 1 Hundred → 10 Tens",
                "left_label": f"Take 1 Hundred ({h_orig} → {max(0, h_orig - 1)} hundreds left)",
                "right_label": "1 Hundred = 10 Tens (helps borrow across 0)",
                "leftover": 0,
            }
        elif rule_id == "M1":
            o_prod = (a % 10) * b
            regroup = {
                "mode": "carry_mult",
                "title": "Multiplication Regrouping: Ones → Carried Tens",
                "left_label": f"{a % 10} × {b} = {o_prod}",
                "right_label": f"Carry {o_prod // 10} ten(s), write {o_prod % 10}",
                "leftover": o_prod % 10,
                "carry_count": o_prod // 10,
            }
        elif rule_id == "P1":
            short_n = b if len(str(b)) < len(str(a)) else a
            regroup = {
                "mode": "align_ones",
                "title": "Column Alignment: Match the Ones Column",
                "left_label": f"Place {short_n} on the right (Ones column), not shifted left",
                "right_label": f"Aligned right: {a} {op} {b} = {value}",
                "leftover": short_n % 10,
            }

    return {
        "value": value,
        "hundreds": hundreds,
        "tens": tens,
        "ones": ones,
        "expanded": expanded,
        "caption": caption,
        "highlight": highlight,
        "regroup": regroup,
    }


# jana langkah pengiraan satu per satu ikut lajur
def build_step_by_step(op: str, a: int, b: int) -> list[str]:
    steps: list[str] = []

    if op == "+":
        da = digits_lsb(a)
        db = digits_lsb(b)
        max_len = max(len(da), len(db))
        carry = 0
        for i in range(max_len):
            col = COL_NAMES.get(i, f"Column {i + 1}")
            x = da[i] if i < len(da) else 0
            y = db[i] if i < len(db) else 0
            total = x + y + carry
            digit = total % 10
            next_carry = total // 10
            carry_txt = f" + {carry} (carry)" if carry else ""
            if next_carry:
                next_col = COL_NAMES.get(i + 1, "the next column")
                steps.append(
                    f"{col}: {x} + {y}{carry_txt} = {total}. Write {digit} and carry {next_carry} to {next_col}."
                )
            else:
                steps.append(f"{col}: {x} + {y}{carry_txt} = {total}. Write {digit}.")
            carry = next_carry
        if carry:
            col = COL_NAMES.get(max_len, "Next column")
            steps.append(f"{col}: Bring down the carried {carry}.")
        steps.append(f"Final answer: {a} + {b} = {a + b}.")
        return steps

    if op == "-":
        if a < b:
            steps.append(f"{a} is smaller than {b}, giving {a - b}.")
            return steps
        da = digits_lsb(a)
        db = digits_lsb(b)
        max_len = max(len(da), len(db))
        da.extend([0] * (max_len - len(da)))
        db.extend([0] * (max_len - len(db)))
        work = da[:]
        for i in range(max_len):
            col = COL_NAMES.get(i, f"Column {i + 1}")
            top = work[i]
            bot = db[i]
            if top < bot:
                # cari lajur sebelah kiri yang bukan sifar untuk pinjam
                j = i + 1
                while j < max_len and work[j] == 0:
                    j += 1
                if j < max_len:
                    src_col = COL_NAMES.get(j, f"Column {j + 1}")
                    old_src = work[j]
                    work[j] -= 1
                    for k in range(j - 1, i, -1):
                        work[k] = 9
                    work[i] += 10
                    if j == i + 1:
                        steps.append(
                            f"{col}: {top} is smaller than {bot}. Borrow 1 from {src_col} "
                            f"({old_src} becomes {work[j]}), so {top} becomes {work[i]}. "
                            f"Now {work[i]} − {bot} = {work[i] - bot}."
                        )
                    else:
                        mid_col = COL_NAMES.get(i + 1, "the middle column")
                        steps.append(
                            f"{col}: {top} is smaller than {bot} and {mid_col} is 0. "
                            f"Borrow from {src_col} ({old_src} becomes {work[j]}), {mid_col} becomes 9, "
                            f"and {top} becomes {work[i]}. Now {work[i]} − {bot} = {work[i] - bot}."
                        )
            else:
                steps.append(f"{col}: {top} − {bot} = {top - bot}. Write {top - bot}.")
        steps.append(f"Final answer: {a} − {b} = {a - b}.")
        return steps

    if op == "×":
        if a == 0 or b == 0:
            steps.append(f"Any number multiplied by 0 equals 0: {a} × {b} = 0.")
            return steps
        if b == 10:
            steps.append(f"Multiplying by 10 shifts every digit one place left: {a} × 10 = {a * 10}.")
            return steps
        if b <= 9:
            da = digits_lsb(a)
            carry = 0
            for i, x in enumerate(da):
                col = COL_NAMES.get(i, f"Column {i + 1}")
                prod = x * b + carry
                digit = prod % 10
                next_carry = prod // 10
                carry_txt = f" + {carry} (carry)" if carry else ""
                if next_carry:
                    next_col = COL_NAMES.get(i + 1, "the next column")
                    steps.append(
                        f"{col}: {x} × {b}{carry_txt} = {prod}. Write {digit} and carry {next_carry} to {next_col}."
                    )
                else:
                    steps.append(f"{col}: {x} × {b}{carry_txt} = {prod}. Write {digit}.")
                carry = next_carry
            if carry:
                col = COL_NAMES.get(len(da), "Next column")
                steps.append(f"{col}: Bring down the carried {carry}.")
            steps.append(f"Final answer: {a} × {b} = {a * b}.")
            return steps
        steps.append(f"Multiply {a} by {b} to get {a * b}.")
        return steps

    if op == "÷":
        if b == 0:
            steps.append(f"Division by 0 is undefined because you cannot split {a} into 0 equal groups.")
            return steps
        if a == 0:
            steps.append(f"Sharing 0 items among {b} groups gives 0 in each group: 0 ÷ {b} = 0.")
            return steps
        q = a // b
        rem = a % b
        steps.append(f"Ask: how many equal groups of {b} fit into {a}?")
        steps.append(f"Multiply to check: {b} × {q} = {b * q}.")
        if rem == 0:
            steps.append(f"Final answer: {a} ÷ {b} = {q} (no remainder).")
        else:
            steps.append(f"Quotient is {q} with remainder {rem}.")
        return steps

    return steps


def format_question(op: str, a: int, b: int) -> str:
    return f"{a} {op} {b}"


# ringkaskan nota kotak carry/pinjam murid untuk dipapar dalam trace
def _summarize_workings(workings: Optional[dict[str, Any]]) -> Optional[str]:
    if not workings:
        return None
    carries = workings.get("carries") or {}
    crossed = workings.get("crossed") or []
    notes = []
    for col_key, val in sorted(carries.items(), key=lambda kv: int(kv[0]), reverse=True):
        val_str = str(val).strip()
        if val_str:
            col_name = COL_NAMES.get(int(col_key), f"Col {col_key}")
            notes.append(f"{col_name} box={val_str}")
    if crossed:
        c_names = [
            COL_NAMES.get(int(idx), f"Col {idx}")
            for idx in sorted(set(int(x) for x in crossed), reverse=True)
        ]
        notes.append(f"crossed out: {', '.join(c_names)}")
    return "; ".join(notes) if notes else None


# fungsi utama enjin inferens: banding jawapan, uji rule satu-satu, pulangkan hasil
def evaluate_answer(
    op: str,
    a: int,
    b: int,
    student_ans: int,
    workings: Optional[dict[str, Any]] = None,
) -> dict:
    correct_ans = calc_correct(op, a, b)
    div_by_zero = op == "÷" and b == 0
    applicable_rules = [r for r in RULES if op in r.ops]
    worked_steps = build_step_by_step(op, a, b)

    trace: list[dict] = []
    q_text = format_question(op, a, b)

    # rekod kotak carry/pinjam dalam trace kalau murid guna
    work_summary = _summarize_workings(workings)
    if work_summary:
        trace.append({"status": "", "code": "Workings", "text": f"Manual column notes: {work_summary}"})

    # semak jawapan murid dengan jawapan sebenar dulu
    if div_by_zero:
        compare_msg = f"Compare {student_ans} with {q_text}: no answer exists (divisor is 0)"
        trace.append({"status": "", "code": "Engine", "text": compare_msg})
    elif student_ans == correct_ans:
        compare_msg = f"Compare {student_ans} with the correct answer ({correct_ans}): match"
        trace.append({"status": "hit", "code": "Engine", "text": compare_msg})
        for r in applicable_rules:
            trace.append({"status": "skip", "code": r.id, "text": f"{r.name} (skipped)"})
        return {
            "is_correct": True,
            "division_by_zero": False,
            "question": q_text,
            "correct_answer": correct_ans,
            "matched_rule": None,
            "feedback_kind": "ok",
            "feedback_title": "Correct!",
            "feedback_html": f"Well done: <b>{q_text} = {correct_ans}</b>. You earned a star!",
            "steps": worked_steps,
            "base10": build_base10(correct_ans),
            "trace": trace,
        }
    else:
        compare_msg = f"Compare {student_ans} with the correct answer ({correct_ans}): differs"
        trace.append({"status": "", "code": "Engine", "text": compare_msg})

    # kalau salah, uji setiap rule IF-THEN ikut turutan
    fired_rule = None
    for r in applicable_rules:
        if fired_rule is not None:
            trace.append({"status": "skip", "code": r.id, "text": f"{r.name} (skipped)"})
            continue

        matched = r.test(op, a, b, student_ans, correct_ans, workings)
        trace.append({
            "status": "fired" if matched else "",
            "code": r.id,
            "text": f"IF {r.condition_text}: {'fires' if matched else 'no match'}",
        })
        if matched:
            fired_rule = r

    # kalau ada rule padan, pulangkan penerangan & visual regrouping
    if fired_rule is not None:
        return {
            "is_correct": False,
            "division_by_zero": div_by_zero,
            "question": q_text,
            "correct_answer": correct_ans,
            "matched_rule": {
                "id": fired_rule.id,
                "name": fired_rule.name,
                "condition": fired_rule.condition_text,
            },
            "feedback_kind": "fix",
            "feedback_title": "Check your steps",
            "feedback_html": fired_rule.explain(op, a, b, student_ans, correct_ans, workings),
            "steps": worked_steps,
            "base10": None if div_by_zero else build_base10(correct_ans, op=op, a=a, b=b, rule_id=fired_rule.id),
            "trace": trace,
        }

    # kalau tiada rule padan, simpan sebagai corak tidak diketahui untuk guru semak
    trace.append({
        "status": "fired",
        "code": "Log",
        "text": "No rule matches; saved under unknown pattern for teacher review",
    })
    return {
        "is_correct": False,
        "division_by_zero": False,
        "question": q_text,
        "correct_answer": correct_ans,
        "matched_rule": None,
        "feedback_kind": "review",
        "feedback_title": "Saved for teacher review",
        "feedback_html": (
            f"I haven’t seen an answer like <b>{student_ans}</b> before. "
            f"Check the step-by-step working below, and your teacher can review this attempt too."
        ),
        "steps": worked_steps,
        "base10": build_base10(correct_ans),
        "trace": trace,
    }


# jana soalan rawak ikut tahap (1-3) dan operasi
def generate_question(op: str, level: int, force_mistake: bool = False) -> dict:
    level = max(1, min(3, int(level)))
    a, b = 12, 5

    for _ in range(400):
        if op == "+":
            ranges = [((5, 20), (5, 20)), ((15, 80), (15, 80)), ((100, 600), (100, 350))]
            (la, ha), (lb, hb) = ranges[level - 1]
            a, b = random.randint(la, ha), random.randint(lb, hb)
            if force_mistake and not has_ones_carry(a, b):
                continue
        elif op == "-":
            a_ranges = [(12, 30), (40, 99), (200, 900)]
            la, ha = a_ranges[level - 1]
            a = random.randint(la, ha)
            if level == 1:
                b = random.randint(3, a - 2)
            elif level == 2:
                b = random.randint(11, a - 5)
            else:
                b = random.randint(101, a - 5)
            if force_mistake:
                ones_flip = (a % 10) < (b % 10)
                tens_ok = ((b // 10) % 10) < ((a // 10) % 10)
                if not (ones_flip and tens_ok):
                    continue
        elif op == "×":
            a_ranges = [(3, 10), (12, 49), (100, 250)]
            la, ha = a_ranges[level - 1]
            a = random.randint(la, ha)
            if level == 1:
                b = random.choice([2, 5, 10] if not force_mistake else [2, 5])
            else:
                b = random.randint(2, 5 if level == 2 else 9)
            if force_mistake and (b > 9 or no_carry_mult(a, b) == a * b):
                continue
        elif op == "÷":
            b = random.choice([2, 5, 10]) if level == 1 else random.randint(2, 9)
            q_ranges = [(2, 10), (3, 12), (10, 40)]
            lq, hq = q_ranges[level - 1]
            a = b * random.randint(lq, hq)
        else:
            raise ValueError(f"Unsupported operation: {op}")
        break

    correct_ans = calc_correct(op, a, b)
    suggested_mistake = None
    if force_mistake and correct_ans is not None:
        if op == "+":
            suggested_mistake = correct_ans - 10
        elif op == "-":
            suggested_mistake = col_abs_sub(a, b)
        elif op == "×":
            suggested_mistake = no_carry_mult(a, b)
        elif op == "÷":
            suggested_mistake = correct_ans + 1

    return {
        "op": op,
        "level": level,
        "a": a,
        "b": b,
        "suggested_mistake": suggested_mistake,
    }
