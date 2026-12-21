# Simpan semua 14 rule IF-THEN untuk kesan kesilapan matematik murid

from dataclasses import dataclass
from typing import Any, Callable, Optional


# pecahkan nombor kepada digit dari rumah sa ke kiri
def digits_lsb(n: int) -> list[int]:
    return [int(d) for d in str(abs(n))[::-1]]


# kira jawapan sebenar (return None kalau bahagi 0)
def calc_correct(op: str, a: int, b: int) -> Optional[int]:
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "×":
        return a * b
    if op == "÷":
        return None if b == 0 else a // b
    raise ValueError(f"Unsupported operation: {op}")


# simulasi darab setiap digit tanpa carry
def no_carry_mult(a: int, b: int) -> int:
    parts = [str((d * b) % 10) for d in digits_lsb(a)]
    return int("".join(reversed(parts)))


# simulasi tolak nombor besar tolak kecil setiap lajur tanpa pinjam
def col_abs_sub(a: int, b: int) -> int:
    pa = digits_lsb(a)
    pb = digits_lsb(b)
    max_len = max(len(pa), len(pb))
    res = []
    for i in range(max_len):
        da = pa[i] if i < len(pa) else 0
        db = pb[i] if i < len(pb) else 0
        res.append(str(abs(da - db)))
    return int("".join(reversed(res)))


# semak sama ada rumah sa perlu carry (>= 10)
def has_ones_carry(a: int, b: int) -> bool:
    return (a % 10) + (b % 10) >= 10


# semak sama ada rumah puluh perlu carry (termasuk carry dari sa)
def has_tens_carry(a: int, b: int) -> bool:
    carry_in = 1 if has_ones_carry(a, b) else 0
    return ((a // 10) % 10) + ((b // 10) % 10) + carry_in >= 10


# semak sama ada operasi tolak perlu pinjam dari rumah ratus
def needs_hundreds_borrow(a: int, b: int) -> bool:
    if a < 100:
        return False
    ones_borrow = 1 if (a % 10) < (b % 10) else 0
    tens_a = ((a // 10) % 10) - ones_borrow
    tens_b = (b // 10) % 10
    return tens_a < tens_b


# semak sama ada murid salah sejajarkan lajur nombor (contoh 24 + 5 dikira jadi 24 + 50 = 74)
def detect_alignment_shift(op: str, a: int, b: int, student_ans: int) -> Optional[tuple[int, int]]:
    if op not in ("+", "-") or a <= 0 or b <= 0:
        return None
    la, lb = len(str(a)), len(str(b))
    if la == lb:
        return None
    diff = abs(la - lb)
    if op == "+":
        short_n = a if la < lb else b
        other_n = b if la < lb else a
        for k in range(1, diff + 1):
            shifted = short_n * (10 ** k)
            if other_n + shifted == student_ans:
                return (short_n, shifted)
    elif op == "-" and la > lb:
        for k in range(1, diff + 1):
            shifted = b * (10 ** k)
            if a - shifted == student_ans and student_ans >= 0:
                return (b, shifted)
    return None


# semak kalau jawapan murid sebenarnya betul untuk operasi lain
def find_other_operation(op: str, a: int, b: int, student_ans: int) -> Optional[str]:
    for alt in ("+", "-", "×", "÷"):
        if alt == op:
            continue
        if alt == "÷":
            if b != 0 and a % b == 0 and (a // b) == student_ans:
                return alt
        else:
            if calc_correct(alt, a, b) == student_ans:
                return alt
    return None


# baca nilai dalam kotak carry/pinjam (0=sa, 1=puluh, 2=ratus)
def get_carry_int(workings: Optional[dict[str, Any]], col_index: int) -> Optional[int]:
    if not workings:
        return None
    carries = workings.get("carries") or {}
    raw = carries.get(str(col_index))
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return int(str(raw).strip())
    except ValueError:
        return None


# semak sama ada murid dah potong digit atas pada lajur tertentu
def is_crossed(workings: Optional[dict[str, Any]], col_index: int) -> bool:
    if not workings:
        return False
    crossed = workings.get("crossed") or []
    return col_index in crossed or str(col_index) in crossed


# penerangan dinamik ikut kotak carry/pinjam yang murid isi
def _explain_A1(op: str, a: int, b: int, s: int, c: Optional[int], w: Optional[dict]) -> str:
    ones_sum = (a % 10) + (b % 10)
    tens_carry = get_carry_int(w, 1)
    if tens_carry == 1:
        return (
            f"Good job writing the carry <b>1</b> in the box above the Tens column! "
            f"You just forgot to <b>add that carried 1</b> when counting the Tens column. "
            f"Add it in and you get <b>{c}</b>."
        )
    if w is not None and tens_carry is None:
        return (
            f"In the Ones column, {a % 10} + {b % 10} = {ones_sum}. "
            f"You wrote {ones_sum % 10}, but the carry box above the Tens column is empty. "
            f"Put <b>1</b> in the carry box above the Tens column, then add. The answer is <b>{c}</b>."
        )
    return (
        f"In the Ones column, {a % 10} + {b % 10} = {ones_sum}. "
        f"You wrote {ones_sum % 10}, but don’t forget to carry <b>1 ten</b> "
        f"to the Tens column. Then the answer is <b>{c}</b>."
    )


def _explain_A2(op: str, a: int, b: int, s: int, c: Optional[int], w: Optional[dict]) -> str:
    hund_carry = get_carry_int(w, 2)
    if hund_carry == 1:
        return (
            f"Nice job putting <b>1</b> in the carry box above the Hundreds column! "
            f"Remember to <b>add that carried 1</b> to the Hundreds digits to get <b>{c}</b>."
        )
    return (
        f"The Tens column made 10 or more, so put <b>1</b> in the carry box above the "
        f"Hundreds column and add it in. That gives <b>{c}</b>."
    )


def _explain_C1(op: str, a: int, b: int, s: int, c: Optional[int], w: Optional[dict]) -> str:
    written = get_carry_int(w, 1)
    ones_sum = (a % 10) + (b % 10)
    return (
        f"Check the carry box above the Tens column. You wrote <b>{written}</b>, "
        f"but in the Ones column {a % 10} + {b % 10} = {ones_sum}, so we only carry <b>1</b> ten "
        f"(not {written}). Change the carry box to <b>1</b> to get <b>{c}</b>."
    )


def _explain_S2(op: str, a: int, b: int, s: int, c: Optional[int], w: Optional[dict]) -> str:
    tens_digit = (a // 10) % 10
    expected_tens = tens_digit - 1
    if w is not None and not is_crossed(w, 1) and get_carry_int(w, 1) is None:
        return (
            f"You borrowed 1 ten for the Ones column, but you didn’t cross out the Tens digit. "
            f"Click the <b>{tens_digit}</b> in the Tens column to cross it out and write "
            f"<b>{expected_tens}</b> in the box above it. Then you get <b>{c}</b>."
        )
    return (
        f"After borrowing 1 ten for the Ones column, the Tens digit of {a} becomes 1 smaller "
        f"(<b>{expected_tens}</b>). Cross it out first before subtracting. The answer is <b>{c}</b>."
    )


def _explain_S3(op: str, a: int, b: int, s: int, c: Optional[int], w: Optional[dict]) -> str:
    hund_digit = a // 100
    expected_hund = hund_digit - 1
    if w is not None and not is_crossed(w, 2) and get_carry_int(w, 2) is None:
        return (
            f"You borrowed 1 hundred into the Tens column, so click the <b>{hund_digit}</b> "
            f"in the Hundreds column to cross it out and write <b>{expected_hund}</b> above it. "
            f"That gives <b>{c}</b>."
        )
    return (
        f"You borrowed 1 hundred into the Tens column, so the Hundreds digit of {a} "
        f"becomes 1 smaller (from {hund_digit} to {expected_hund}). Cross it out first. "
        f"The answer is <b>{c}</b>."
    )


def _explain_P1(op: str, a: int, b: int, s: int, c: Optional[int], w: Optional[dict]) -> str:
    shift = detect_alignment_shift(op, a, b, s)
    short_n, shifted_n = shift if shift else (min(a, b), min(a, b) * 10)
    return (
        f"Watch your column alignment! You lined up <b>{short_n}</b> too far to the left, "
        f"treating it like <b>{shifted_n}</b> instead of <b>{short_n}</b>. "
        f"Always line up the rightmost digits in the <b>Ones</b> column first. "
        f"That gives <b>{c}</b>."
    )


# struktur data untuk setiap rule
@dataclass(frozen=True)
class Rule:
    id: str
    ops: tuple[str, ...]
    name: str
    condition_text: str
    test: Callable[[str, int, int, int, Optional[int], Optional[dict]], bool]
    explain: Callable[[str, int, int, int, Optional[int], Optional[dict]], str]


# senarai 14 rule IF-THEN dalam knowledge base
RULES: list[Rule] = [
    # rule sifar (Z1 - Z3)
    Rule(
        id="Z1",
        ops=("÷",),
        name="Division by zero",
        condition_text="divisor = 0",
        test=lambda op, a, b, s, c, w: b == 0,
        explain=lambda op, a, b, s, c, w: (
            f"You can’t share {a} things between 0 friends, so "
            f"<b>{a} ÷ 0 has no answer</b>. Try sharing between 2 or more!"
        ),
    ),
    Rule(
        id="Z2",
        ops=("×",),
        name="Zero property of multiplication",
        condition_text="a factor is 0",
        test=lambda op, a, b, s, c, w: (a == 0 or b == 0) and s != 0,
        explain=lambda op, a, b, s, c, w: (
            f"Zero groups of anything is nothing, so <b>{a} × {b} = 0</b>."
        ),
    ),
    Rule(
        id="Z3",
        ops=("÷",),
        name="Zero divided by a number",
        condition_text="dividend = 0 and divisor ≠ 0",
        test=lambda op, a, b, s, c, w: a == 0 and b != 0 and s != 0,
        explain=lambda op, a, b, s, c, w: (
            f"If you have nothing to share between {b} friends, everyone gets nothing. "
            f"<b>0 ÷ {b} = 0</b>."
        ),
    ),

    # rule tambah (C1, A3, A1, A2)
    Rule(
        id="C1",
        ops=("+",),
        name="Wrong carry digit written",
        condition_text="ones carry needed, tens carry box ≠ 1, and answer reflects that wrong carry",
        test=lambda op, a, b, s, c, w: (
            c is not None
            and has_ones_carry(a, b)
            and (get_carry_int(w, 1) is not None)
            and get_carry_int(w, 1) != 1
            and s == c + (get_carry_int(w, 1) - 1) * 10
        ),
        explain=_explain_C1,
    ),
    Rule(
        id="A3",
        ops=("+",),
        name="Forgot both ones and tens carries",
        condition_text="ones and tens both carry, and answer is 110 too low",
        test=lambda op, a, b, s, c, w: (
            c is not None and has_ones_carry(a, b) and has_tens_carry(a, b) and s == c - 110
        ),
        explain=lambda op, a, b, s, c, w: (
            f"Both the Ones column ({a % 10} + {b % 10} = {a % 10 + b % 10}) and the Tens column "
            f"made 10 or more. Remember to <b>carry 1 ten</b> into the Tens carry box and "
            f"<b>carry 1 hundred</b> into the Hundreds carry box. That gives <b>{c}</b>."
        ),
    ),
    Rule(
        id="A1",
        ops=("+",),
        name="Forgot the ones carry",
        condition_text="ones sum ≥ 10 and answer is 10 too low",
        test=lambda op, a, b, s, c, w: (
            c is not None and has_ones_carry(a, b) and s == c - 10
        ),
        explain=_explain_A1,
    ),
    Rule(
        id="A2",
        ops=("+",),
        name="Forgot the tens carry",
        condition_text="tens sum ≥ 10 and answer is 100 too low",
        test=lambda op, a, b, s, c, w: (
            c is not None and has_tens_carry(a, b) and s == c - 100
        ),
        explain=_explain_A2,
    ),

    # rule tolak (S1 - S3)
    Rule(
        id="S1",
        ops=("-",),
        name="Smaller-from-larger subtraction",
        condition_text="answer equals column-wise |top − bottom|",
        test=lambda op, a, b, s, c, w: (
            c is not None and col_abs_sub(a, b) == s and s != c
        ),
        explain=lambda op, a, b, s, c, w: (
            f"In the Ones column {a % 10} is smaller than {b % 10}, so we can’t flip them. "
            f"Click the Tens digit to cross it out and <b>borrow 1 ten</b>: {a % 10} becomes "
            f"{a % 10 + 10}, and {a % 10 + 10} − {b % 10} = {a % 10 + 10 - b % 10}. "
            f"The answer is <b>{c}</b>."
        ),
    ),
    Rule(
        id="S2",
        ops=("-",),
        name="Forgot to reduce the tens after borrowing",
        condition_text="ones borrow needed and answer is 10 too high",
        test=lambda op, a, b, s, c, w: (
            c is not None and (a % 10) < (b % 10) and s == c + 10
        ),
        explain=_explain_S2,
    ),
    Rule(
        id="S3",
        ops=("-",),
        name="Forgot to reduce the hundreds after borrowing",
        condition_text="hundreds borrow needed (including across zero) and answer is 100 too high",
        test=lambda op, a, b, s, c, w: (
            c is not None and needs_hundreds_borrow(a, b) and s == c + 100
        ),
        explain=_explain_S3,
    ),

    # rule darab (M1)
    Rule(
        id="M1",
        ops=("×",),
        name="Forgot the multiplication carry",
        condition_text="answer equals digit-by-digit products without carry",
        test=lambda op, a, b, s, c, w: (
            c is not None and 0 <= b <= 9 and no_carry_mult(a, b) == s and s != c
        ),
        explain=lambda op, a, b, s, c, w: (
            f"Multiply {b} by the Ones digit ({a % 10}) first. When it is 10 or more, write the ones "
            f"digit underneath and put the <b>carry digit</b> in the top carry box of the next column. "
            f"The answer is <b>{c}</b>."
        ),
    ),

    # rule bahagi (D1)
    Rule(
        id="D1",
        ops=("÷",),
        name="Off by one group",
        condition_text="|student answer − quotient| = 1",
        test=lambda op, a, b, s, c, w: c is not None and abs(s - c) == 1,
        explain=lambda op, a, b, s, c, w: (
            f"Check by multiplying back: {b} × {s} = {b * s}, but we started with {a}. "
            f"Try <b>{c}</b>, because {b} × {c} = {b * c}."
        ),
    ),

    # rule salah sejajar lajur nilai tempat (P1)
    Rule(
        id="P1",
        ops=("+", "-"),
        name="Column alignment mistake",
        condition_text="numbers have different lengths and shorter number was shifted left by 10× or 100×",
        test=lambda op, a, b, s, c, w: (
            c is not None and s != c and detect_alignment_shift(op, a, b, s) is not None
        ),
        explain=_explain_P1,
    ),

    # rule umum kalau tersilap tanda operasi (G1)
    Rule(
        id="G1",
        ops=("+", "-", "×", "÷"),
        name="Used a different operation",
        condition_text="answer matches another operation (+, −, ×, or ÷)",
        test=lambda op, a, b, s, c, w: find_other_operation(op, a, b, s) is not None,
        explain=lambda op, a, b, s, c, w: (
            f"Your answer matches <b>{a} {find_other_operation(op, a, b, s)} {b}</b>. "
            f"Look at the sign again. This question uses <b>{op}</b>, so the answer is <b>{c}</b>."
        ),
    ),
]


RULE_MAP: dict[str, Rule] = {rule.id: rule for rule in RULES}


# dapatkan nama rule ikut ID
def get_rule_name(rule_id: Optional[str]) -> str:
    if not rule_id:
        return "Unknown pattern"
    rule = RULE_MAP.get(rule_id)
    return rule.name if rule else rule_id


# senarai rule untuk paparan dashboard guru
def list_rules_metadata() -> list[dict]:
    return [
        {
            "id": r.id,
            "ops": list(r.ops),
            "name": r.name,
            "condition": r.condition_text,
        }
        for r in RULES
    ]
