"""CSV 가져오기/내보내기 형식. 공통: UTF-8, 헤더 포함."""
from __future__ import annotations

import csv
from collections.abc import Iterable, Iterator
from pathlib import Path

from .errors import DataFileError
from .models import Transaction
from .repository import atomic_writer

COLUMNS = ("date", "type", "category", "amount", "memo", "tags")
REQUIRED = COLUMNS[:4]


def read_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    """(줄 번호, 행)을 한 건씩 yield한다."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:  # Excel이 붙이는 BOM도 허용
            reader = csv.DictReader(file)
            missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
            if missing:
                raise DataFileError(
                    f"CSV 헤더에 필수 컬럼이 없습니다: {', '.join(missing)}",
                    f"첫 줄을 {','.join(COLUMNS)} 형식으로 작성하세요.",
                )
            for row in reader:
                yield reader.line_num, {c: row.get(c) or "" for c in COLUMNS}
    except FileNotFoundError:
        raise DataFileError(f"파일을 찾을 수 없습니다: {path}", "파일 경로를 확인하세요.") from None
    except UnicodeDecodeError:
        raise DataFileError("CSV 파일이 UTF-8이 아닙니다.", "'CSV UTF-8' 형식으로 다시 저장하세요.") from None
    except csv.Error as error:
        raise DataFileError(f"CSV 형식이 올바르지 않습니다: {error}", "따옴표와 쉼표를 확인하세요.") from None


def write_rows(path: Path, transactions: Iterable[Transaction]) -> int:
    count = 0
    with atomic_writer(path) as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        for tx in transactions:
            writer.writerow([tx.date, tx.type, tx.category, tx.amount, tx.memo, ",".join(tx.tags)])
            count += 1
    return count
