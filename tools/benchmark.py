"""거래 10만 건으로 처리 시간과 최대 메모리를 잰다. 실행: python tools/benchmark.py"""
import sys
import tempfile
import time
import tracemalloc
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from budget_app import csv_io  # noqa: E402
from budget_app.models import Transaction, TransactionFilter  # noqa: E402
from budget_app.repository import to_line  # noqa: E402
from budget_app.service import BudgetService  # noqa: E402

COUNT = 100_000


def measure(label, func):
    started = time.perf_counter()
    func()
    seconds = time.perf_counter() - started
    tracemalloc.start()  # 메모리 추적은 느려지므로 시간과 따로 잰다.
    func()
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    print(f"{label} | {seconds:.2f}초 | {peak:.2f}MB")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        service = BudgetService(Path(tmp))
        repo = service._transactions
        with repo.path.open("w", encoding="utf-8", newline="") as file:
            for i in range(1, COUNT + 1):
                file.write(to_line(Transaction(
                    id=f"TX-{i:06d}", type="expense", date=f"2024-{i % 12 + 1:02d}-{i % 28 + 1:02d}",
                    amount=i, category="food", memo=f"점심 {i}", tags=("meal",)).to_dict()))
        csv_path = Path(tmp) / "all.csv"
        csv_io.write_rows(csv_path, repo.iter_all())
        print(f"Python {sys.version.split()[0]}, {COUNT:,}건")
        print(f"파일 크기: JSONL {repo.path.stat().st_size / 1e6:.1f}MB, CSV {csv_path.stat().st_size / 1e6:.1f}MB")

        def drain(items):
            deque(items, maxlen=0)

        def load_all():
            rows = sorted(repo.iter_all(), key=lambda t: (t.date, t.id), reverse=True)
            return rows[:20]

        measure("비교용: 전부 메모리에 올려 정렬 후 20건", load_all)
        measure("list --limit 20", lambda: drain(service.latest(20)))
        measure("search (전체 일치)", lambda: drain(service.search(TransactionFilter())))
        measure("summary", lambda: service.summary("2024-01", 5))
        measure("CSV 행 읽기만", lambda: drain(csv_io.read_rows(csv_path)))
        measure("JSONL 파싱+검증", lambda: drain(repo.iter_all()))


if __name__ == "__main__":
    main()
