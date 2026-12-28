import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from budget_app.cli import main
from budget_app.formatter import display_width, fit


class AppTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "data"

    def run_app(self, *args, inputs=()):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch("builtins.input", side_effect=[*inputs, EOFError]):
            try:
                code = main(["--data-dir", str(self.data), *map(str, args)])
            except SystemExit as stop:
                code = stop.code
        self.assertNotIn("Traceback", out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def ok(self, *args, inputs=()):
        code, out, err = self.run_app(*args, inputs=inputs)
        self.assertEqual(code, 0, err)
        return out

    def fails(self, *args, inputs=()):
        code, _, err = self.run_app(*args, inputs=inputs)
        self.assertNotEqual(code, 0)
        self.assertIn("[오류]", err)
        self.assertIn("[힌트]", err)
        return err

    def add(self, date="2024-01-15", kind="expense", category="food", amount="15000", memo="점심", tags="meal"):
        return self.ok("add", inputs=[date, kind, category, amount, memo, tags])

    def rows(self, name="transactions"):
        text = (self.data / f"{name}.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines()]

    def test_add_persists_and_prints_id(self):
        self.assertIn("id=TX-000001", self.add())
        self.assertEqual(self.rows()[0]["tags"], ["meal"])
        for name in ("transactions", "categories", "budgets"):
            self.assertTrue((self.data / f"{name}.jsonl").exists())

    def test_data_survives_restart(self):
        """매번 새 프로세스로 실행해, 종료 후에도 데이터가 파일에 남는지 확인한다."""
        def run(*args, text=""):
            result = subprocess.run(
                [sys.executable, "-m", "budget_app", *args, "--data-dir", str(self.data)],
                input=text, capture_output=True, encoding="utf-8", timeout=30,
                cwd=Path(__file__).parent.parent, env={**os.environ, "PYTHONUTF8": "1"})
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

        def snapshot():
            return [run("list"), run("summary", "--month", "2024-01"), run("category", "list")]

        run("add", text="2024-01-15\nexpense\nfood\n15000\n점심\nmeal\n")
        run("budget", "set", "--month", "2024-01", "--amount", "500000")
        before = snapshot()
        self.assertIn("TX-000001", before[0])
        self.assertIn("500,000원", before[1])
        self.assertEqual(snapshot(), before)

    def test_add_reprompts_on_invalid_values(self):
        code, out, err = self.run_app("add", inputs=[
            "2024-13-40", "2024-1-5", "2024-01-15", "spend", "expense",
            "cafe", "n", "cafe", "y", "0", "-5", "1.5", "4,500", "", ""])
        self.assertEqual(code, 0)
        self.assertEqual(err.count("[오류]"), 8)
        self.assertEqual((self.rows()[0]["category"], self.rows()[0]["amount"]), ("cafe", 4500))

    def test_interrupted_add_saves_nothing(self):
        self.fails("add", inputs=["2024-01-15"])
        self.assertEqual(self.rows(), [])

    def test_list_is_newest_first_with_limit(self):
        for date in ("2024-01-10", "2024-03-01", "2024-02-01", "2024-03-01"):
            self.add(date=date)
        out = self.ok("list", "--limit", 3)
        self.assertEqual([l[:9] for l in out.splitlines()[2:]], ["TX-000004", "TX-000002", "TX-000003"])

    def test_search_filters(self):
        self.add(date="2024-01-01", memo="Lunch")
        self.add(date="2024-01-31", category="transport", memo="버스", tags="bus,work")
        self.add(date="2024-02-01", kind="income", category="salary", memo="월급")
        cases = [
            (["--from", "2024-01-31", "--to", "2024-02-01"], ["TX-000003", "TX-000002"]),
            (["--category", "food"], ["TX-000001"]), (["--type", "income"], ["TX-000003"]),
            (["--q", "lunch"], ["TX-000001"]), (["--tag", "work"], ["TX-000002"]),
            (["--type", "expense", "--tag", "work"], ["TX-000002"]),
        ]
        for args, expected in cases:
            with self.subTest(args=args):
                self.assertEqual([l[:9] for l in self.ok("search", *args).splitlines()[2:]], expected)
        self.assertIn("데이터 없음", self.ok("search", "--q", "없는말"))
        self.fails("search", "--from", "2024-02-01", "--to", "2024-01-01")

    def test_summary_budget_and_warning(self):
        self.assertIn("데이터 없음", self.ok("summary", "--month", "2024-01"))
        self.add(kind="income", category="salary", amount="3000000")
        self.add(category="rent", amount="150000")
        self.add(amount="45000")
        self.add(category="transport", amount="20000")
        self.add(date="2024-02-01", amount="999")
        self.ok("budget", "set", "--month", "2024-01", "--amount", "500000")
        out = self.ok("summary", "--month", "2024-01", "--top", 2)
        for text in ("3,000,000원", "215,000원", "2,785,000원", "43.0%", "1) rent 150,000원", "2) food 45,000원"):
            self.assertIn(text, out)
        self.assertNotIn("transport", out)
        self.assertNotIn("[경고]", out)
        self.ok("budget", "set", "--month", "2024-01", "--amount", "200000")
        self.assertIn("[경고] 예산을 15,000원 초과", self.ok("summary", "--month", "2024-01"))
        self.assertIn("200,000", self.ok("budget", "list"))

    def test_update_changes_only_given_fields(self):
        self.add()
        self.ok("update", "--id", "TX-000001", "--amount", "20000", "--memo", "")
        row = self.rows()[0]
        self.assertEqual((row["amount"], row["memo"], row["category"]), (20000, "", "food"))
        self.fails("update", "--id", "TX-000001")
        self.fails("update", "--id", "TX-000001", "--category", "nope")
        self.assertIn("없는 데이터", self.fails("update", "--id", "TX-999999", "--amount", "1"))

    def test_delete_and_id_is_not_reused(self):
        self.add()
        self.add()
        self.ok("delete", "--id", "TX-000002")
        self.assertIn("없는 데이터", self.fails("delete", "--id", "TX-000002"))
        self.assertIn("TX-000003", self.add())

    def test_failed_replace_keeps_original(self):
        self.add()
        before = (self.data / "transactions.jsonl").read_bytes()
        with patch("budget_app.repository.os.replace", side_effect=PermissionError(13, "denied")):
            self.fails("delete", "--id", "TX-000001")
        self.assertEqual((self.data / "transactions.jsonl").read_bytes(), before)
        self.assertEqual(list(self.data.glob("*.tmp")), [])

    def test_corrupted_file_is_reported_not_overwritten(self):
        self.add()
        path = self.data / "transactions.jsonl"
        path.write_bytes(path.read_bytes() + b'{"id": "TX-0000')
        before = path.read_bytes()
        self.assertIn("2번째 줄", self.fails("delete", "--id", "TX-000001"))
        self.assertEqual(path.read_bytes(), before)

    def test_malformed_stored_values_are_reported_as_corruption(self):
        self.add()
        path = self.data / "transactions.jsonl"
        good = self.rows()[0]
        for change in ({"id": "X"}, {"id": "TX-abc"}, {"id": 5}, {"memo": 5}, {"tags": None}, {"tags": [1]},
                       {"amount": "10"}, {"date": "2024-13-01"}, {"extra": 1}):
            with self.subTest(change=change):
                path.write_text(json.dumps({**good, **change}) + "\n", encoding="utf-8")
                self.assertIn("손상", self.fails("list"))

    def test_folder_given_instead_of_csv(self):
        self.assertIn("폴더입니다", self.fails("import", "--from", self.root))
        self.assertIn("폴더입니다", self.fails("export", "--out", self.root, "--month", "2024-01"))

    def test_category(self):
        self.assertIn("category=book", self.ok("category", "add", inputs=["book"]))
        self.fails("category", "add", "--name", "book")
        self.ok("category", "remove", "--name", "book")
        self.fails("category", "remove", "--name", "book")
        self.add()
        self.fails("category", "remove", "--name", "food")
        self.ok("category", "remove", "--name", "food", "--replace-with", "etc")
        self.assertEqual(self.rows()[0]["category"], "etc")
        self.assertNotIn("food", self.ok("category", "list"))

    def test_export_import_round_trip(self):
        self.add(memo='쉼표, "따옴표"', tags="a,b")
        self.add(date="2024-02-01")
        target = self.root / "out.csv"
        self.fails("export", "--out", target)
        self.assertIn("(1 records)", self.ok("export", "--out", target, "--month", "2024-01"))
        self.assertTrue(target.read_text(encoding="utf-8").startswith("date,type,category,amount,memo,tags"))
        self.assertIn("imported=1, skipped=0", self.ok("import", "--from", target))
        first, _, copied = self.rows()
        self.assertEqual({**first, "id": copied["id"]}, copied)

    def test_import_skips_bad_rows_and_rejects_bad_files(self):
        source = self.root / "in.csv"
        source.write_text(
            "date,type,category,amount\n2024-01-01,expense,food,100\n2024-99-01,expense,food,1\n"
            "2024-01-01,expense,nope,1\n2024-01-01,expense,food,-1\n2024-01-01\n", encoding="utf-8-sig")
        self.assertIn("imported=1, skipped=4", self.ok("import", "--from", source))
        source.write_text("date,amount\n", encoding="utf-8")
        self.fails("import", "--from", source)
        source.write_bytes("date,type,category,amount,memo\n2024-01-01,expense,food,1,점심".encode("cp949"))
        self.fails("import", "--from", source)
        self.fails("import", "--from", self.root / "none.csv")
        self.assertEqual(len(self.rows()), 1)

    def test_strict_import_is_all_or_nothing(self):
        self.add()
        before = (self.data / "transactions.jsonl").read_bytes()
        source = self.root / "in.csv"
        good = "date,type,category,amount\n2024-01-01,expense,food,100\n"
        source.write_text(good + "2024-01-01,expense,food,-1\n", encoding="utf-8")
        self.assertIn("3번째 줄", self.fails("import", "--from", source, "--strict"))
        self.assertEqual((self.data / "transactions.jsonl").read_bytes(), before)
        source.write_text(good, encoding="utf-8")
        self.assertIn("imported=1, skipped=0", self.ok("import", "--from", source, "--strict"))

    def test_recurring_is_idempotent_and_clamps_day(self):
        self.fails("recurring", "generate", "--month", "2024-02")
        rule = ["31", "expense", "rent", "500000", "월세", ""]
        self.ok("recurring", "add", inputs=rule)
        self.assertIn("생성=1", self.ok("recurring", "generate", "--month", "2024-02"))
        self.assertIn("생성=0, 이미 있음=1", self.ok("recurring", "generate", "--month", "2024-02"))
        self.assertEqual([r["date"] for r in self.rows()], ["2024-02-29"])
        self.fails("category", "remove", "--name", "rent")
        self.ok("recurring", "remove", "--id", "RC-000001")
        self.ok("recurring", "add", inputs=rule)
        self.assertIn("생성=1", self.ok("recurring", "generate", "--month", "2024-02"))

    def test_backup(self):
        self.add()
        self.ok("backup")
        self.ok("backup")
        archives = list((self.data / "backups").glob("backup_*.zip"))
        self.assertEqual(len(archives), 2)
        with zipfile.ZipFile(archives[0]) as archive:
            self.assertEqual(archive.read("transactions.jsonl"), (self.data / "transactions.jsonl").read_bytes())

    def test_help_and_usage_errors(self):
        for args in ([], ["add"], ["list"], ["search"], ["summary"], ["update"], ["delete"], ["budget"],
                     ["budget", "set"], ["category"], ["category", "remove"], ["import"], ["export"],
                     ["recurring"], ["recurring", "generate"], ["backup"]):
            with self.subTest(args=args):
                self.assertIn("usage", self.ok(*args, "--help"))
        self.assertIn("데이터 없음", self.ok("list", "-limit", "3"))
        self.fails()
        self.fails("unknown")
        self.fails("list", "--limit", "0")
        self.fails("summary", "--month", "2024-13")

    def test_korean_alignment(self):
        self.assertEqual(display_width(fit("한글 메모", 12)), 12)
        self.assertEqual(display_width(fit("아주 길고 긴 한글 메모", 11)), 11)


if __name__ == "__main__":
    unittest.main()
