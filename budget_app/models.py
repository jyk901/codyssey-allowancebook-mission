"""모델 계층: 데이터 구조와 값 검증 규칙. 파일이나 화면은 전혀 모른다."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from .errors import ValidationError

INCOME = "income"
EXPENSE = "expense"
TYPES = (INCOME, EXPENSE)


# --- 문자열 입력 -> 검증된 값 -------------------------------------------------

def parse_date(text: str) -> str:
    text = text.strip()
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            raise ValueError
        date.fromisoformat(text)
    except ValueError:
        raise ValidationError("날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).", "예: 2024-01-15") from None
    return text


def parse_month(text: str) -> str:
    text = text.strip()
    try:
        parse_date(text + "-01")
    except ValidationError:
        raise ValidationError("월 형식이 올바르지 않습니다 (YYYY-MM).", "예: 2024-01") from None
    return text


def parse_type(text: str) -> str:
    text = text.strip().lower()
    if text not in TYPES:
        raise ValidationError("허용되지 않은 타입입니다.", "income(수입) 또는 expense(지출)를 입력하세요.")
    return text


def parse_amount(text: str) -> int:
    digits = text.strip().replace(",", "")
    if not re.fullmatch(r"[0-9]{1,15}", digits) or int(digits) == 0:
        raise ValidationError("금액은 0보다 큰 정수여야 합니다.", "예: 15000")
    return int(digits)


def parse_day(text: str) -> int:
    text = text.strip()
    if not re.fullmatch(r"[0-9]{1,2}", text) or not 1 <= int(text) <= 31:
        raise ValidationError("반복일은 1~31 사이의 정수여야 합니다.", "예: 25 (매월 25일)")
    return int(text)


def parse_category(text: str) -> str:
    text = text.strip()
    if not text or not text.isprintable():
        raise ValidationError("카테고리명이 비어 있거나 사용할 수 없는 문자가 있습니다.", "예: food")
    return text


def parse_tags(text: str) -> tuple[str, ...]:
    """'a, b,a' -> ('a', 'b'). 공백과 중복을 제거하고 순서는 유지한다."""
    return tuple(dict.fromkeys(t.strip() for t in text.split(",") if t.strip()))


def _check_amount(value: Any) -> None:
    if type(value) is not int or value <= 0:
        raise ValidationError("금액은 0보다 큰 정수여야 합니다.", "예: 15000")


def _check_stored(data: dict[str, Any], prefix: str) -> dict[str, Any]:
    """파일에서 읽은 한 건의 id, 메모, 태그 형식을 확인한다."""
    tags = data.get("tags", [])
    if not (
        re.fullmatch(rf"{prefix}-[0-9]+", data["id"])
        and isinstance(data.get("memo", ""), str)
        and isinstance(tags, list) and all(isinstance(tag, str) for tag in tags)
    ):
        raise ValidationError("저장된 데이터의 형식이 올바르지 않습니다.")
    return {**data, "tags": tuple(tags)}


# --- 데이터 모델 ---------------------------------------------------------------

@dataclass(frozen=True)
class Transaction:
    """거래 1건. id가 빈 문자열이면 아직 저장되지 않은 거래다."""

    id: str
    type: str
    date: str
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()
    source: str = ""  # 반복 내역이 만든 거래면 'RC-000001@2024-01' (중복 생성 방지)

    def __post_init__(self) -> None:
        parse_type(self.type)
        parse_date(self.date)
        _check_amount(self.amount)
        parse_category(self.category)

    @property
    def month(self) -> str:
        return self.date[:7]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Transaction:
        return cls(**_check_stored(data, "TX"))


@dataclass(frozen=True)
class Budget:
    month: str
    amount: int

    def __post_init__(self) -> None:
        parse_month(self.month)
        _check_amount(self.amount)


@dataclass(frozen=True)
class RecurringRule:
    """매월 day일에 반복되는 내역. 그 달에 day일이 없으면 말일로 처리한다."""

    id: str
    type: str
    day: int
    amount: int
    category: str
    memo: str = ""
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        parse_type(self.type)
        parse_day(str(self.day))
        _check_amount(self.amount)
        parse_category(self.category)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RecurringRule:
        return cls(**_check_stored(data, "RC"))


@dataclass(frozen=True)
class TransactionFilter:
    """검색/내보내기 조건. None인 조건은 무시하고 나머지는 AND로 결합한다."""

    date_from: str | None = None
    date_to: str | None = None
    month: str | None = None
    category: str | None = None
    type: str | None = None
    keyword: str | None = None
    tag: str | None = None

    def __post_init__(self) -> None:
        # YYYY-MM-DD는 문자열 비교 순서가 곧 날짜 순서다.
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValidationError("시작일이 종료일보다 늦습니다.", "--from 날짜를 --to 날짜 이전으로 지정하세요.")

    def matches(self, tx: Transaction) -> bool:
        return (
            (self.date_from is None or tx.date >= self.date_from)
            and (self.date_to is None or tx.date <= self.date_to)
            and (self.month is None or tx.month == self.month)
            and (self.category is None or tx.category == self.category)
            and (self.type is None or tx.type == self.type)
            and (self.keyword is None or self.keyword.casefold() in tx.memo.casefold())
            and (self.tag is None or self.tag in tx.tags)
        )


@dataclass(frozen=True)
class MonthlySummary:
    month: str
    count: int
    income: int
    expense: int
    top_expenses: list[tuple[str, int]]
    budget: int | None

    @property
    def balance(self) -> int:
        return self.income - self.expense

    @property
    def usage_rate(self) -> float | None:
        return None if self.budget is None else self.expense / self.budget * 100


@dataclass(frozen=True)
class ImportResult:
    imported: int
    skipped: int
    reasons: list[str]  # 건너뛴 이유 (앞의 일부만)
