"""저장소 계층: JSONL 파일 입출력만 담당한다.

- 읽기: 제너레이터(yield)로 한 줄씩 읽어 파일 전체를 메모리에 올리지 않는다.
- 쓰기: 임시 파일에 모두 쓴 뒤 os.replace로 교체한다. 도중에 실패해도 원본은 그대로다.
"""
from __future__ import annotations

import heapq
import json
import os
import tempfile
import zipfile
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import IO, Any

from .errors import AppError, DataFileError, NotFoundError
from .models import Budget, RecurringRule, Transaction, parse_category

DEFAULT_CATEGORIES = ("food", "transport", "rent", "salary", "etc")


@contextmanager
def atomic_writer(path: Path) -> Iterator[IO[str]]:
    """with 블록이 정상 종료될 때만 path를 새 내용으로 교체한다."""
    # os.replace가 원자적이려면 임시 파일이 같은 폴더(같은 드라이브)에 있어야 한다.
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with open(fd, "w", encoding="utf-8", newline="") as file:
            yield file
            file.flush()
            os.fsync(file.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def to_line(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False) + "\n"


class JsonlFile:
    """한 줄에 JSON 객체 하나를 담는 파일."""

    def __init__(self, path: Path) -> None:
        self.path = path
        if not path.exists():
            path.touch()

    def iter_items(self, build: Callable[[dict[str, Any]], Any]) -> Iterator[tuple[int, Any]]:
        """(줄 시작 위치, 객체)를 한 건씩 yield한다.

        손상된 줄을 조용히 건너뛰면 다음 재작성 때 데이터가 사라지므로 오류로 알린다.
        """
        offset = 0
        with self.path.open("rb") as file:
            for number, line in enumerate(file, start=1):
                if line.strip():
                    yield offset, self._parse(line, build, f"{number}번째 줄")
                offset += len(line)

    def read_at(self, offsets: Iterable[int], build: Callable[[dict[str, Any]], Any]) -> Iterator[Any]:
        with self.path.open("rb") as file:
            for offset in offsets:
                file.seek(offset)
                yield self._parse(file.readline(), build, f"{offset}바이트 위치")

    def _parse(self, line: bytes, build: Callable[[dict[str, Any]], Any], where: str) -> Any:
        try:
            return build(json.loads(line))
        except (ValueError, TypeError, KeyError, AttributeError, AppError):
            raise DataFileError(
                f"저장 파일이 손상되었습니다: {self.path} ({where})",
                "해당 줄을 고치거나 backups 폴더의 백업으로 복구하세요.",
            ) from None

    def write_all(self, rows: Iterable[dict[str, Any]]) -> None:
        with atomic_writer(self.path) as file:
            for row in rows:
                file.write(to_line(row))


class SequenceStore:
    """마지막 발급 번호를 기억해, 삭제된 id가 다시 쓰이지 않게 한다."""

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / "sequences.jsonl")

    def _load(self) -> dict[str, int]:
        return dict(item for _, item in self._file.iter_items(lambda d: (d["name"], int(d["last"]))))

    def last(self, name: str) -> int:
        return self._load().get(name, 0)

    def save(self, name: str, number: int) -> None:
        self._file.write_all({"name": n, "last": v} for n, v in {**self._load(), name: number}.items())


def _id_number(item_id: str) -> int:
    return int(item_id.split("-")[1])


class TransactionRepository:
    """거래 파일을 '어떻게' 읽고 쓰는지만 책임진다. 카테고리 등록 여부 같은 업무 규칙은 모른다."""

    PREFIX = "TX"

    def __init__(self, data_dir: Path, sequences: SequenceStore) -> None:
        self._file = JsonlFile(data_dir / "transactions.jsonl")
        self._sequences = sequences

    @property
    def path(self) -> Path:
        return self._file.path

    def iter_all(self) -> Iterator[Transaction]:
        """저장된 순서대로 한 건씩."""
        for _, tx in self._file.iter_items(Transaction.from_dict):
            yield tx

    def iter_latest(
        self, predicate: Callable[[Transaction], bool] = lambda tx: True, limit: int | None = None
    ) -> Iterator[Transaction]:
        """조건에 맞는 거래를 최신순(날짜, id 내림차순)으로 한 건씩.

        1) 파일을 스트리밍하며 (날짜, 번호, 줄 위치)만 모아 정렬하고
        2) 그 위치로 이동해 거래를 하나씩 읽는다.
        거래 본문은 메모리에 쌓이지 않고, limit이 있으면 위치 정보도 limit개만 유지한다.
        """
        keys = (
            (tx.date, _id_number(tx.id), offset)
            for offset, tx in self._file.iter_items(Transaction.from_dict)
            if predicate(tx)
        )
        ordered = sorted(keys, reverse=True) if limit is None else heapq.nlargest(limit, keys)
        yield from self._file.read_at((offset for _, _, offset in ordered), Transaction.from_dict)

    def append_many(self, items: Iterable[Transaction]) -> list[str]:
        """새 id를 붙여 한꺼번에 저장하고 id 목록을 돌려준다(전부 저장되거나 전혀 안 되거나)."""
        number = max((_id_number(tx.id) for tx in self.iter_all()), default=0)
        number = max(number, self._sequences.last(self.PREFIX))
        ids: list[str] = []
        with atomic_writer(self.path) as file:
            for tx in self.iter_all():
                file.write(to_line(tx.to_dict()))
            for item in items:
                number += 1
                ids.append(f"{self.PREFIX}-{number:06d}")
                file.write(to_line(replace(item, id=ids[-1]).to_dict()))
        if ids:
            self._sequences.save(self.PREFIX, number)
        return ids

    def update(self, tx_id: str, changes: dict[str, Any]) -> Transaction:
        updated: Transaction | None = None
        with atomic_writer(self.path) as file:
            for tx in self.iter_all():
                if tx.id == tx_id:
                    tx = updated = replace(tx, **changes)
                file.write(to_line(tx.to_dict()))
            if updated is None:
                raise self._not_found(tx_id)  # 임시 파일만 버려지고 원본은 그대로
        return updated

    def delete(self, tx_id: str) -> None:
        found = False
        with atomic_writer(self.path) as file:
            for tx in self.iter_all():
                if tx.id == tx_id:
                    found = True
                else:
                    file.write(to_line(tx.to_dict()))
            if not found:
                raise self._not_found(tx_id)

    def replace_category(self, old: str, new: str) -> None:
        self._file.write_all(
            (replace(tx, category=new) if tx.category == old else tx).to_dict() for tx in self.iter_all()
        )

    @staticmethod
    def _not_found(tx_id: str) -> NotFoundError:
        return NotFoundError(f"없는 데이터입니다: id={tx_id}", "list 또는 search 명령으로 id를 확인하세요.")


class CategoryStore:
    """카테고리 목록. 비어 있으면 기본 카테고리를 자동 생성한다."""

    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / "categories.jsonl")
        if not self.all():
            self.save(list(DEFAULT_CATEGORIES))

    def all(self) -> list[str]:
        return [name for _, name in self._file.iter_items(lambda d: parse_category(d["name"]))]

    def save(self, names: list[str]) -> None:
        self._file.write_all({"name": name} for name in names)


class BudgetStore:
    def __init__(self, data_dir: Path) -> None:
        self._file = JsonlFile(data_dir / "budgets.jsonl")

    def all(self) -> dict[str, int]:
        return {b.month: b.amount for _, b in self._file.iter_items(lambda d: Budget(**d))}

    def set(self, budget: Budget) -> None:
        budgets = {**self.all(), budget.month: budget.amount}
        self._file.write_all({"month": m, "amount": a} for m, a in sorted(budgets.items()))


class RecurringStore:
    PREFIX = "RC"

    def __init__(self, data_dir: Path, sequences: SequenceStore) -> None:
        self._file = JsonlFile(data_dir / "recurring.jsonl")
        self._sequences = sequences

    def all(self) -> list[RecurringRule]:
        return [rule for _, rule in self._file.iter_items(RecurringRule.from_dict)]

    def save(self, rules: Iterable[RecurringRule]) -> None:
        self._file.write_all(asdict(rule) for rule in rules)

    def add(self, rule: RecurringRule) -> str:
        rules = self.all()
        number = max([self._sequences.last(self.PREFIX), *(_id_number(r.id) for r in rules)]) + 1
        # 번호를 먼저 기록한다. 재사용된 번호는 '이미 생성된 내역'으로 오인되기 때문이다.
        self._sequences.save(self.PREFIX, number)
        rule = replace(rule, id=f"{self.PREFIX}-{number:06d}")
        self.save([*rules, rule])
        return rule.id


def create_backup(data_dir: Path) -> Path:
    """모든 JSONL 파일을 타임스탬프가 붙은 zip 하나로 묶는다."""
    backup_dir = data_dir / "backups"
    backup_dir.mkdir(exist_ok=True)
    target = backup_dir / f"backup_{datetime.now():%Y%m%d_%H%M%S_%f}.zip"
    tmp = target.with_suffix(".tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(data_dir.glob("*.jsonl")):
                archive.write(path, path.name)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    return target
