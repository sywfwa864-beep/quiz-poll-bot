#!/usr/bin/env python3
"""محلّل أسئلة الاختبار (Quiz Poll) — يحوّل نصًا مكتوبًا بسرعة إلى أسئلة جاهزة للإرسال.

الصيغ المدعومة (أي واحدة فيهم):

1) تعليم الإجابة الصحيحة بعلامة ✅:
    ما عاصمة مصر؟
    القاهرة ✅
    الإسكندرية
    الجيزة
    أسوان

2) بحروف الاختيارات وسطر إجابة:
    ما عاصمة مصر؟
    أ) القاهرة
    ب) الإسكندرية
    ج) الجيزة
    د) أسوان
    الإجابة: أ
    شرح: القاهرة هي العاصمة منذ عهد الفاطميين.   (اختياري)

3) أسئلة كتير في رسالة واحدة، بين كل سؤال والتاني سطر فيه ---
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

# حدود Telegram الرسمية لاستطلاعات الاختبار (Quiz Poll)
MAX_QUESTION_LEN = 300
MAX_OPTION_LEN = 100
MAX_EXPLANATION_LEN = 200
MIN_OPTIONS = 2
MAX_OPTIONS = 10

ARABIC_LETTERS = ["أ", "ب", "ج", "د", "هـ", "و", "ز", "ح", "ط", "ي"]
# خريطة حرف الإجابة -> رقم الاختيار (بنقبل أ/ا وه/هـ)
_LETTER_INDEX = {
    "أ": 0, "ا": 0, "ب": 1, "ج": 2, "د": 3, "ه": 4, "هـ": 4,
    "و": 5, "ز": 6, "ح": 7, "ط": 8, "ي": 9,
}

_CORRECT_MARKS = ["✅", "✔️", "✔", "✓", "⭐", "🌟", "(صح)", "(صحيحة)"]

_OPTION_PREFIX = re.compile(
    r"^\s*(?:"
    r"[أابجدهوزحطي]\s*[\)\.\:\-]"          # أ) ب. ج: د-
    r"|[a-jA-J]\s*[\)\.\:\-]"              # a) b. c:
    r"|\d{1,2}\s*[\)\.\-]"                 # 1) 2. 3-
    r"|[-•·]\s+"                           # - اختيار
    r")\s*"
)
_ANSWER_LINE = re.compile(
    r"^\s*(?:الإجابة(?:\s+الصحيحة)?|الاجابة(?:\s+الصحيحة)?|الصح|answer|correct)\s*[:：\-]\s*(.+)$",
    re.IGNORECASE,
)
_EXPLANATION_LINE = re.compile(
    r"^\s*(?:شرح|الشرح|تفسير|تعليل|explanation)\s*[:：\-]\s*(.+)$",
    re.IGNORECASE,
)
_SEPARATOR = re.compile(r"^\s*(?:-{3,}|={3,}|\*{3,}|_{3,})\s*$")
_QUESTION_NUMBERING = re.compile(
    r"^\s*(?:(?:س|سؤال)\s*\d+\s*[:：\-]|\d{1,3}\s*[\)\.\-])\s+"
)


@dataclass
class Quiz:
    question: str
    options: list[str]
    correct_index: int
    explanation: str = ""


@dataclass
class ParseResult:
    quizzes: list[Quiz] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _strip_correct_mark(text: str) -> tuple[str, bool]:
    """يشيل علامة الصح من الاختيار ويرجع (النص النظيف، هل كان معلّمًا؟)."""
    marked = False
    cleaned = text.strip()
    for mark in _CORRECT_MARKS:
        if mark in cleaned:
            marked = True
            cleaned = cleaned.replace(mark, " ").strip()
    # نجمة في الآخر أو الأول: اختيار* أو *اختيار
    if cleaned.endswith("*") and len(cleaned) > 1:
        marked = True
        cleaned = cleaned[:-1].strip()
    if cleaned.startswith("*") and len(cleaned) > 1:
        marked = True
        cleaned = cleaned[1:].strip()
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—")
    return cleaned, marked


def _resolve_answer(value: str, options: list[str]) -> int | None:
    """يحوّل قيمة سطر «الإجابة:» لرقم اختيار: حرف، رقم، أو نص الاختيار نفسه."""
    v = value.strip().strip("✅✔✓⭐ ").strip()
    if not v:
        return None
    # حرف عربي واحد (أ/ب/ج...) أو هـ
    if v in _LETTER_INDEX:
        idx = _LETTER_INDEX[v]
        return idx if idx < len(options) else None
    # حرف لاتيني واحد
    if len(v) == 1 and v.lower() in "abcdefghij":
        idx = ord(v.lower()) - ord("a")
        return idx if idx < len(options) else None
    # رقم الاختيار (1 = أول اختيار)
    if v.isdigit():
        idx = int(v) - 1
        return idx if 0 <= idx < len(options) else None
    # نص الاختيار نفسه (مطابقة تامة أو جزئية)
    for i, opt in enumerate(options):
        if opt.strip() == v:
            return i
    for i, opt in enumerate(options):
        if v in opt or opt in v:
            return i
    return None


def _parse_block(lines: list[str], number: int, result: ParseResult) -> None:
    label = f"السؤال {number}"
    answer_value: str | None = None
    explanation_parts: list[str] = []
    body: list[str] = []

    for line in lines:
        m = _ANSWER_LINE.match(line)
        if m:
            answer_value = m.group(1).strip()
            continue
        m = _EXPLANATION_LINE.match(line)
        if m:
            explanation_parts.append(m.group(1).strip())
            continue
        body.append(line)

    if not body:
        result.errors.append(f"{label}: فاضي، مفيش سؤال ولا اختيارات.")
        return

    # أول سطر اختيار بيحدد نهاية نص السؤال
    first_option_at = next(
        (i for i, line in enumerate(body) if _OPTION_PREFIX.match(line)), None
    )
    if first_option_at is None:
        # صيغة بسيطة: أول سطر هو السؤال وباقي السطور اختيارات
        question_lines, option_lines = body[:1], body[1:]
    else:
        question_lines = body[:first_option_at]
        option_lines = body[first_option_at:]

    if not question_lines:
        result.errors.append(f"{label}: مفيش نص سؤال قبل الاختيارات.")
        return

    question = " ".join(question_lines).strip()
    question = _QUESTION_NUMBERING.sub("", question, count=1).strip()

    options: list[str] = []
    marked_indexes: list[int] = []
    for raw in option_lines:
        text = _OPTION_PREFIX.sub("", raw, count=1)
        text, marked = _strip_correct_mark(text)
        if marked:
            marked_indexes.append(len(options))
        options.append(text)

    # تحديد الإجابة الصحيحة
    correct_index: int | None = None
    if len(marked_indexes) > 1:
        result.errors.append(
            f"{label}: فيه أكتر من اختيار معلّم بـ ✅، علّم واحد بس."
        )
        return
    if marked_indexes:
        correct_index = marked_indexes[0]
    if answer_value is not None:
        from_answer = _resolve_answer(answer_value, options)
        if from_answer is None:
            result.errors.append(
                f"{label}: سطر الإجابة «{answer_value}» مش مطابق لأي اختيار."
            )
            return
        if correct_index is not None and correct_index != from_answer:
            result.errors.append(
                f"{label}: علامة ✅ وسطر «الإجابة:» مش متفقين، راجعهم."
            )
            return
        correct_index = from_answer
    if correct_index is None:
        result.errors.append(
            f"{label}: مش عارف الإجابة الصحيحة. علّمها بـ ✅ أو اكتب سطر «الإجابة: ب»."
        )
        return

    # التحقق من حدود Telegram
    if not question:
        result.errors.append(f"{label}: نص السؤال فاضي.")
        return
    if len(question) > MAX_QUESTION_LEN:
        result.errors.append(
            f"{label}: السؤال {len(question)} حرف، وTelegram بيقبل {MAX_QUESTION_LEN} بالكتير. اختصره."
        )
        return
    if not (MIN_OPTIONS <= len(options) <= MAX_OPTIONS):
        result.errors.append(
            f"{label}: الاختيارات {len(options)}، وTelegram بيقبل من {MIN_OPTIONS} لـ {MAX_OPTIONS}."
        )
        return
    for i, opt in enumerate(options):
        if not opt:
            result.errors.append(f"{label}: الاختيار رقم {i + 1} فاضي.")
            return
        if len(opt) > MAX_OPTION_LEN:
            result.errors.append(
                f"{label}: الاختيار «{opt[:30]}…» طوله {len(opt)} حرف، والحد {MAX_OPTION_LEN}. اختصره."
            )
            return
    if len(set(options)) != len(options):
        result.warnings.append(f"{label}: فيه اختيارات مكررة بنفس النص.")

    explanation = " ".join(explanation_parts).strip()
    if len(explanation) > MAX_EXPLANATION_LEN:
        explanation = explanation[: MAX_EXPLANATION_LEN - 1].rstrip() + "…"
        result.warnings.append(
            f"{label}: الشرح كان أطول من {MAX_EXPLANATION_LEN} حرف فاتقصّر عشان Telegram يقبله."
        )

    result.quizzes.append(
        Quiz(question=question, options=options,
             correct_index=correct_index, explanation=explanation)
    )


def parse_questions(text: str) -> ParseResult:
    """يحوّل رسالة (سؤال أو أسئلة مفصولة بـ ---) لقائمة أسئلة جاهزة + أخطاء واضحة."""
    result = ParseResult()
    blocks: list[list[str]] = [[]]
    for raw_line in text.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip()
        if _SEPARATOR.match(line):
            blocks.append([])
        elif line:
            blocks[-1].append(line)

    blocks = [b for b in blocks if b]
    if not blocks:
        result.errors.append("الرسالة فاضية. ابعت سؤال واختياراته وعلّم الصح بـ ✅.")
        return result

    for i, block in enumerate(blocks, start=1):
        _parse_block(block, i, result)
    return result


def shuffled(quiz: Quiz, rng: random.Random | None = None) -> Quiz:
    """يرجع نسخة من السؤال باختيارات متلخبطة والإجابة الصحيحة متظبطة مكانها."""
    rng = rng or random
    order = list(range(len(quiz.options)))
    rng.shuffle(order)
    return Quiz(
        question=quiz.question,
        options=[quiz.options[i] for i in order],
        correct_index=order.index(quiz.correct_index),
        explanation=quiz.explanation,
    )
