"""출력 포맷 계층: 데이터를 정렬된 문자열로 바꾼다(외부 라이브러리 없음)."""
from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Iterator, Sequence

from .models import MonthlySummary, RecurringRule, Transaction

Column = tuple[str, int, bool]  # (제목, 너비, 오른쪽 정렬 여부)

# 스트리밍 출력이라 전체 행을 미리 볼 수 없으므로 열 너비를 고정한다.
TX_COLUMNS: tuple[Column, ...] = (
    ("ID", 9, False), ("날짜", 10, False), ("타입", 7, False), ("카테고리", 12, False),
    ("금액", 13, True), ("메모", 24, False), ("태그", 16, False),
)
RULE_COLUMNS: tuple[Column, ...] = (
    ("ID", 9, False), ("매월", 4, True), ("타입", 7, False), ("카테고리", 12, False),
    ("금액", 13, True), ("메모", 24, False), ("태그", 16, False),
)


def _char_width(char: str) -> int:
    return 2 if unicodedata.east_asian_width(char) in "WF" else 1


def display_width(text: str) -> int:
    """터미널에서 차지하는 칸 수. 한글은 2칸이다."""
    return sum(map(_char_width, text))


def fit(text: str, width: int, right: bool = False) -> str:
    """텍스트를 정확히 width칸으로 맞춘다. 넘치면 '..'로 줄인다."""
    text = " ".join(text.split())
    if display_width(text) > width:
        kept, used = "", 0
        for char in text:
            if used + _char_width(char) > width - 2:
                break
            kept += char
            used += _char_width(char)
        text = kept + ".."
    padding = " " * (width - display_width(text))
    return padding + text if right else text + padding


def _table(columns: Sequence[Column], rows: Iterable[Sequence[str]]) -> Iterator[str]:
    yield " | ".join(fit(title, width, right) for title, width, right in columns).rstrip()
    yield "-+-".join("-" * width for _, width, _ in columns)
    for row in rows:
        yield " | ".join(fit(v, width, right) for v, (_, width, right) in zip(row, columns)).rstrip()


def transaction_table(transactions: Iterable[Transaction]) -> Iterator[str]:
    return _table(TX_COLUMNS, (
        (t.id, t.date, t.type, t.category, f"{t.amount:,}", t.memo, ",".join(t.tags)) for t in transactions
    ))


def rule_table(rules: Iterable[RecurringRule]) -> Iterator[str]:
    return _table(RULE_COLUMNS, (
        (r.id, str(r.day), r.type, r.category, f"{r.amount:,}", r.memo, ",".join(r.tags)) for r in rules
    ))


def summary_lines(summary: MonthlySummary) -> Iterator[str]:
    yield f"[{summary.month} 요약]"
    if summary.count == 0:
        yield "데이터 없음"
    else:
        yield f"총 수입: {summary.income:,}원"
        yield f"총 지출: {summary.expense:,}원"
        yield f"잔액: {summary.balance:,}원"
    if summary.budget is not None:
        yield f"예산: {summary.budget:,}원 (사용률 {summary.usage_rate:.1f}%)"
        if summary.expense > summary.budget:
            yield f"[경고] 예산을 {summary.expense - summary.budget:,}원 초과했습니다!"
    if summary.top_expenses:
        yield ""
        yield f"지출 TOP {len(summary.top_expenses)}"
        for rank, (category, amount) in enumerate(summary.top_expenses, start=1):
            yield f"{rank}) {category} {amount:,}원"
