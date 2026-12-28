"""서비스 계층: 가계부의 업무 규칙. 저장소를 조합하며 입력/출력(화면)은 모른다."""
from __future__ import annotations

import calendar
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

from . import csv_io
from .decorators import measure_time
from .errors import AppError, NotFoundError, ValidationError
from .models import (
    EXPENSE, INCOME, Budget, ImportResult, MonthlySummary, RecurringRule, Transaction,
    TransactionFilter, parse_amount, parse_category, parse_date, parse_tags, parse_type,
)
from .repository import (
    BudgetStore, CategoryStore, RecurringStore, SequenceStore, TransactionRepository, create_backup,
)

MAX_REASONS = 10


class BudgetService:
    """'무엇을' 허용하고 계산할지 책임진다. 여러 저장소를 조합하며 파일 형식은 모른다."""

    def __init__(self, data_dir: Path) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = data_dir
        sequences = SequenceStore(data_dir)
        self._transactions = TransactionRepository(data_dir, sequences)
        self._categories = CategoryStore(data_dir)
        self._budgets = BudgetStore(data_dir)
        self._recurring = RecurringStore(data_dir, sequences)

    # --- 거래 ---

    def add(self, tx: Transaction) -> str:
        self.require_category(tx.category)
        return self._transactions.append_many([tx])[0]

    def latest(self, limit: int) -> Iterator[Transaction]:
        return self._transactions.iter_latest(limit=limit)

    def search(self, condition: TransactionFilter) -> Iterator[Transaction]:
        return self._transactions.iter_latest(condition.matches)

    def update(self, tx_id: str, changes: dict[str, Any]) -> Transaction:
        if not changes:
            raise ValidationError("수정할 항목이 없습니다.", "--amount 20000 처럼 바꿀 항목을 지정하세요.")
        if "category" in changes:
            self.require_category(changes["category"])
        return self._transactions.update(tx_id, changes)

    def delete(self, tx_id: str) -> None:
        self._transactions.delete(tx_id)

    # --- 요약/예산 ---

    @measure_time
    def summary(self, month: str, top: int) -> MonthlySummary:
        """파일을 한 번만 스트리밍하면서 누적한다."""
        count = income = expense = 0
        by_category: Counter[str] = Counter()
        for tx in self._transactions.iter_all():
            if tx.month != month:
                continue
            count += 1
            if tx.type == INCOME:
                income += tx.amount
            elif tx.type == EXPENSE:
                expense += tx.amount
                by_category[tx.category] += tx.amount
        return MonthlySummary(
            month, count, income, expense, by_category.most_common(top), self._budgets.all().get(month)
        )

    def set_budget(self, budget: Budget) -> None:
        self._budgets.set(budget)

    def budgets(self) -> dict[str, int]:
        return self._budgets.all()

    # --- 카테고리 ---

    def categories(self) -> list[str]:
        return self._categories.all()

    def require_category(self, name: str) -> str:
        if name not in self.categories():
            raise ValidationError(
                f"등록되지 않은 카테고리입니다: {name}",
                f"사용 가능: {', '.join(self.categories())} (추가: category add)",
            )
        return name

    def add_category(self, name: str) -> None:
        names = self.categories()
        if name in names:
            raise ValidationError(f"이미 있는 카테고리입니다: {name}", "category list로 확인하세요.")
        self._categories.save([*names, name])

    def remove_category(self, name: str, replacement: str | None = None) -> None:
        names = self.categories()
        if name not in names:
            raise NotFoundError(f"없는 카테고리입니다: {name}", "category list로 확인하세요.")
        if replacement is not None:
            self.require_category(replacement)
            if replacement == name:
                raise ValidationError("대체 카테고리가 삭제할 카테고리와 같습니다.", "다른 카테고리를 지정하세요.")

        rules = self._recurring.all()
        in_use = any(tx.category == name for tx in self._transactions.iter_all())
        if in_use or any(rule.category == name for rule in rules):
            if replacement is None:
                raise ValidationError(
                    f"거래 또는 반복 내역에서 사용 중인 카테고리입니다: {name}",
                    f"대체 카테고리를 지정하세요: category remove --name {name} --replace-with <카테고리>",
                )
            # 카테고리를 마지막에 지운다. 중간에 멈춰도 '없는 카테고리'를 쓰는 거래가 생기지 않는다.
            self._transactions.replace_category(name, replacement)
            self._recurring.save(
                [replace(r, category=replacement) if r.category == name else r for r in rules]
            )
        self._categories.save([n for n in names if n != name])

    # --- CSV ---

    @measure_time
    def import_csv(self, path: Path, strict: bool = False) -> ImportResult:
        """올바른 행만 등록하고 잘못된 행은 이유와 함께 건너뛴다.

        strict이면 잘못된 행이 하나라도 있을 때 전체를 취소한다(한 건도 저장하지 않음).
        """
        if path.is_dir():
            raise ValidationError(f"파일이 아니라 폴더입니다: {path}", "CSV 파일 이름까지 적으세요.")
        categories = set(self.categories())
        skipped = 0
        reasons: list[str] = []

        def valid_rows() -> Iterator[Transaction]:
            nonlocal skipped
            for line, row in csv_io.read_rows(path):
                try:
                    category = parse_category(row["category"])
                    if category not in categories:
                        raise ValidationError(f"등록되지 않은 카테고리입니다: {category}")
                    tx = Transaction(
                        id="", type=parse_type(row["type"]), date=parse_date(row["date"]),
                        amount=parse_amount(row["amount"]), category=category,
                        memo=row["memo"].strip(), tags=parse_tags(row["tags"]),
                    )
                except AppError as error:
                    if strict:  # 임시 파일만 버려지므로 원본은 가져오기 전 그대로다.
                        raise ValidationError(
                            f"{line}번째 줄 때문에 전체를 취소했습니다: {error.message}",
                            "CSV를 고친 뒤 다시 실행하거나 --strict 없이 실행하세요.",
                        ) from None
                    skipped += 1
                    if len(reasons) < MAX_REASONS:
                        reasons.append(f"{line}번째 줄: {error.message}")
                    continue
                yield tx

        imported = len(self._transactions.append_many(valid_rows()))
        return ImportResult(imported, skipped, reasons)

    @measure_time
    def export_csv(self, path: Path, condition: TransactionFilter) -> int:
        if path.suffix.lower() == ".jsonl":
            raise ValidationError("내보낼 파일이 저장 데이터를 덮어쓸 수 있습니다.", "예: --out export.csv")
        if path.is_dir():
            raise ValidationError(f"파일이 아니라 폴더입니다: {path}", "파일 이름까지 적으세요. 예: --out export.csv")
        if not path.parent.is_dir():
            raise ValidationError(f"폴더가 없습니다: {path.parent}", "먼저 폴더를 만들어 주세요.")
        return csv_io.write_rows(path, self.search(condition))

    # --- 반복 내역 ---

    def add_recurring(self, rule: RecurringRule) -> str:
        self.require_category(rule.category)
        return self._recurring.add(rule)

    def recurring_rules(self) -> list[RecurringRule]:
        return self._recurring.all()

    def remove_recurring(self, rule_id: str) -> None:
        rules = self._recurring.all()
        remaining = [r for r in rules if r.id != rule_id]
        if len(remaining) == len(rules):
            raise NotFoundError(f"없는 데이터입니다: id={rule_id}", "recurring list로 id를 확인하세요.")
        self._recurring.save(remaining)

    def generate_recurring(self, month: str) -> tuple[list[str], int]:
        """(새로 만든 거래 id 목록, 이미 있어 건너뛴 수). 여러 번 실행해도 중복되지 않는다."""
        rules = self._recurring.all()
        if not rules:
            raise NotFoundError("등록된 반복 내역이 없습니다.", "먼저 recurring add로 등록하세요.")
        existing = {tx.source for tx in self._transactions.iter_all() if tx.source.endswith(f"@{month}")}
        year, month_number = map(int, month.split("-"))
        last_day = calendar.monthrange(year, month_number)[1]
        new = [
            Transaction(
                id="", type=r.type, date=f"{month}-{min(r.day, last_day):02d}", amount=r.amount,
                category=r.category, memo=r.memo, tags=r.tags, source=f"{r.id}@{month}",
            )
            for r in rules
            if f"{r.id}@{month}" not in existing
        ]
        ids = self._transactions.append_many(new) if new else []
        return ids, len(rules) - len(new)

    # --- 백업 ---

    def backup(self) -> Path:
        return create_backup(self.data_dir)
