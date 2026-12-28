"""CLI 계층: 명령 해석, 대화형 입력, 결과 출력."""
from __future__ import annotations

import argparse
import logging
import re
import sys
from collections.abc import Callable, Iterable, Sequence
from itertools import chain
from pathlib import Path
from typing import Any, NoReturn, TypeVar

from . import formatter
from .decorators import handle_errors, log_execution, logger, print_error
from .errors import AppError, ValidationError
from .models import (
    Budget, RecurringRule, Transaction, TransactionFilter, parse_amount, parse_category,
    parse_date, parse_day, parse_month, parse_tags, parse_type,
)
from .service import BudgetService

T = TypeVar("T")


# --- 대화형 입력 -----------------------------------------------------------------

def ask(label: str, parse: Callable[[str], T]) -> T:
    """올바른 값이 들어올 때까지 다시 묻는다."""
    while True:
        try:
            return parse(input(f"{label}: "))
        except AppError as error:
            print_error(error.message, error.hint)


def ask_category(service: BudgetService) -> str:
    """등록된 카테고리를 받는다. 없는 이름이면 바로 등록할지 묻는다."""
    print(f"(등록된 카테고리: {', '.join(service.categories())})")
    while True:
        name = ask("카테고리", parse_category)
        if name in service.categories():
            return name
        print_error(f"등록되지 않은 카테고리입니다: {name}", "새로 등록하거나 다른 이름을 입력하세요.")
        if input(f"'{name}'을(를) 새로 등록할까요? (y/N): ").strip().lower() == "y":
            service.add_category(name)
            return name


# --- 명령 처리 -------------------------------------------------------------------

def print_transactions(transactions: Iterable[Transaction]) -> None:
    iterator = iter(transactions)
    first = next(iterator, None)
    if first is None:
        print("데이터 없음")
        return
    for line in formatter.transaction_table(chain([first], iterator)):
        print(line)


def cmd_add(service: BudgetService, args: argparse.Namespace) -> None:
    tx = Transaction(
        id="",
        date=ask("날짜(YYYY-MM-DD)", parse_date),
        type=ask("타입(income/expense)", parse_type),
        category=ask_category(service),
        amount=ask("금액(양수)", parse_amount),
        memo=ask("메모(선택)", str.strip),
        tags=ask("태그(쉼표로 구분, 없으면 엔터)", parse_tags),
    )
    print(f"[저장 완료] id={service.add(tx)}")


def cmd_list(service: BudgetService, args: argparse.Namespace) -> None:
    print_transactions(service.latest(args.limit))


def cmd_search(service: BudgetService, args: argparse.Namespace) -> None:
    print_transactions(service.search(TransactionFilter(
        date_from=args.date_from, date_to=args.date_to, category=args.category,
        type=args.type, keyword=args.q, tag=args.tag,
    )))


def cmd_summary(service: BudgetService, args: argparse.Namespace) -> None:
    for line in formatter.summary_lines(service.summary(args.month, args.top)):
        print(line)


def cmd_update(service: BudgetService, args: argparse.Namespace) -> None:
    fields = ("date", "type", "category", "amount", "memo", "tags")
    changes: dict[str, Any] = {f: getattr(args, f) for f in fields if getattr(args, f) is not None}
    tx = service.update(args.id, changes)
    print(f"[수정 완료] id={tx.id}")
    print_transactions([tx])


def cmd_delete(service: BudgetService, args: argparse.Namespace) -> None:
    service.delete(args.id)
    print(f"[삭제 완료] id={args.id}")


def cmd_budget_set(service: BudgetService, args: argparse.Namespace) -> None:
    service.set_budget(Budget(args.month, args.amount))
    print(f"[저장 완료] {args.month} 예산 {args.amount:,}원")


def cmd_budget_list(service: BudgetService, args: argparse.Namespace) -> None:
    budgets = {m: a for m, a in service.budgets().items() if args.month in (None, m)}
    if not budgets:
        print("데이터 없음")
    for month, amount in budgets.items():
        print(f"{month} | {amount:,}원")


def cmd_category_add(service: BudgetService, args: argparse.Namespace) -> None:
    name = args.name or ask("카테고리명", parse_category)
    service.add_category(name)
    print(f"[저장 완료] category={name}")


def cmd_category_list(service: BudgetService, args: argparse.Namespace) -> None:
    for name in service.categories():
        print(f"- {name}")


def cmd_category_remove(service: BudgetService, args: argparse.Namespace) -> None:
    name = args.name or ask("삭제할 카테고리명", parse_category)
    service.remove_category(name, args.replace_with)
    print(f"[삭제 완료] category={name}")


def cmd_import(service: BudgetService, args: argparse.Namespace) -> None:
    result = service.import_csv(args.source, args.strict)
    print(f"[완료] imported={result.imported}, skipped={result.skipped}")
    for reason in result.reasons:
        print(f"  - {reason}")
    if result.skipped > len(result.reasons):
        print(f"  - 그 외 {result.skipped - len(result.reasons)}건")


def cmd_export(service: BudgetService, args: argparse.Namespace) -> None:
    if not (args.month or args.date_from or args.date_to):
        raise ValidationError(
            "내보낼 기간이 없습니다.", "--month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD를 지정하세요."
        )
    condition = TransactionFilter(month=args.month, date_from=args.date_from, date_to=args.date_to)
    print(f"[완료] {args.out} ({service.export_csv(args.out, condition)} records)")


def cmd_recurring_add(service: BudgetService, args: argparse.Namespace) -> None:
    rule = RecurringRule(
        id="",
        day=ask("매월 반복일(1-31)", parse_day),
        type=ask("타입(income/expense)", parse_type),
        category=ask_category(service),
        amount=ask("금액(양수)", parse_amount),
        memo=ask("메모(선택)", str.strip),
        tags=ask("태그(쉼표로 구분, 없으면 엔터)", parse_tags),
    )
    print(f"[저장 완료] id={service.add_recurring(rule)}")


def cmd_recurring_list(service: BudgetService, args: argparse.Namespace) -> None:
    rules = service.recurring_rules()
    if not rules:
        print("데이터 없음")
        return
    for line in formatter.rule_table(rules):
        print(line)


def cmd_recurring_remove(service: BudgetService, args: argparse.Namespace) -> None:
    service.remove_recurring(args.id)
    print(f"[삭제 완료] id={args.id}")


def cmd_recurring_generate(service: BudgetService, args: argparse.Namespace) -> None:
    ids, skipped = service.generate_recurring(args.month)
    print(f"[완료] {args.month} 생성={len(ids)}, 이미 있음={skipped}")
    for tx_id in ids:
        print(f"  - {tx_id}")


def cmd_backup(service: BudgetService, args: argparse.Namespace) -> None:
    print(f"[백업 완료] {service.backup()}")


# --- 명령줄 정의 -----------------------------------------------------------------

class Parser(argparse.ArgumentParser):
    """사용법 오류도 '원인 + 힌트' 형식으로 출력하고 종료 코드 2로 끝낸다."""

    def error(self, message: str) -> NoReturn:
        print_error(f"명령을 이해할 수 없습니다: {message}", f"{self.prog} --help 로 사용법을 확인하세요.")
        raise SystemExit(2)


def option(parse: Callable[[str], T]) -> Callable[[str], T]:
    """검증 함수의 오류를 argparse가 이해하는 오류로 바꾼다."""

    def convert(text: str) -> T:
        try:
            return parse(text)
        except AppError as error:
            raise argparse.ArgumentTypeError(f"{error.message} {error.hint}") from None

    return convert


def positive_int(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", text) or int(text) == 0:
        raise argparse.ArgumentTypeError("1 이상의 정수를 입력하세요.")
    return int(text)


def build_parser() -> argparse.ArgumentParser:
    data_dir_help = "저장 폴더 (기본값: ./data)"
    # --data-dir를 명령 앞뒤 어디에 써도 되게 한다. SUPPRESS는 앞에서 준 값을 덮어쓰지 않기 위함이다.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", type=Path, default=argparse.SUPPRESS, metavar="DIR", help=data_dir_help)

    parser = Parser(prog="python -m budget_app", description="나만의 용돈 기입장", allow_abbrev=False)
    parser.add_argument("--data-dir", type=Path, default=Path("data"), metavar="DIR", help=data_dir_help)
    commands = parser.add_subparsers(title="명령", metavar="<command>", required=True)

    def command(group: Any, name: str, help_text: str, handler: Callable[..., None]) -> argparse.ArgumentParser:
        sub = group.add_parser(
            name, help=help_text, description=help_text, parents=[common], allow_abbrev=False
        )
        sub.set_defaults(handler=handler)
        return sub

    def group(name: str, help_text: str) -> Any:
        sub = commands.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)
        return sub.add_subparsers(title="하위 명령", metavar="<action>", required=True)

    def add_period(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--from", dest="date_from", type=option(parse_date), metavar="YYYY-MM-DD", help="시작일(포함)")
        sub.add_argument("--to", dest="date_to", type=option(parse_date), metavar="YYYY-MM-DD", help="종료일(포함)")

    def add_month(sub: argparse.ArgumentParser, required: bool = True) -> None:
        sub.add_argument("--month", type=option(parse_month), required=required, metavar="YYYY-MM", help="대상 월")

    command(commands, "add", "거래 추가 (대화형 입력)", cmd_add)

    sub = command(commands, "list", "최신순 거래 목록", cmd_list)
    sub.add_argument("--limit", type=positive_int, default=20, metavar="N", help="최대 출력 건수 (기본값: 20)")

    sub = command(commands, "search", "조건 검색 (여러 조건은 모두 만족)", cmd_search)
    add_period(sub)
    sub.add_argument("--category", help="카테고리")
    sub.add_argument("--type", type=option(parse_type), metavar="TYPE", help="income 또는 expense")
    sub.add_argument("--q", "-q", metavar="KEYWORD", help="메모 키워드")
    sub.add_argument("--tag", help="태그")

    sub = command(commands, "summary", "월별 요약", cmd_summary)
    add_month(sub)
    sub.add_argument("--top", type=positive_int, default=5, metavar="N", help="지출 상위 카테고리 수 (기본값: 5)")

    sub = command(commands, "update", "거래 수정 (지정한 항목만 변경)", cmd_update)
    sub.add_argument("--id", required=True, help="거래 id")
    sub.add_argument("--date", type=option(parse_date), metavar="YYYY-MM-DD", help="날짜")
    sub.add_argument("--type", type=option(parse_type), metavar="TYPE", help="income 또는 expense")
    sub.add_argument("--category", help="카테고리")
    sub.add_argument("--amount", type=option(parse_amount), help="금액")
    sub.add_argument("--memo", type=str.strip, help='메모 (""이면 지움)')
    sub.add_argument("--tags", type=parse_tags, help='쉼표로 구분한 태그 (""이면 지움)')

    sub = command(commands, "delete", "거래 삭제", cmd_delete)
    sub.add_argument("--id", required=True, help="거래 id")

    budget = group("budget", "월 예산 설정/조회")
    sub = command(budget, "set", "월 예산 저장", cmd_budget_set)
    add_month(sub)
    sub.add_argument("--amount", type=option(parse_amount), required=True, help="예산 금액")
    add_month(command(budget, "list", "예산 조회", cmd_budget_list), required=False)

    category = group("category", "카테고리 관리")
    sub = command(category, "add", "카테고리 추가", cmd_category_add)
    sub.add_argument("--name", type=option(parse_category), help="카테고리명 (생략하면 대화형)")
    command(category, "list", "카테고리 목록", cmd_category_list)
    sub = command(category, "remove", "카테고리 삭제 (사용 중이면 대체 카테고리 필요)", cmd_category_remove)
    sub.add_argument("--name", type=option(parse_category), help="카테고리명 (생략하면 대화형)")
    sub.add_argument("--replace-with", metavar="CATEGORY", help="기존 내역을 옮길 카테고리")

    sub = command(commands, "import", "CSV에서 거래 일괄 등록", cmd_import)
    sub.add_argument("--from", dest="source", type=Path, required=True, metavar="CSV", help="가져올 CSV 파일")
    sub.add_argument("--strict", action="store_true", help="잘못된 행이 하나라도 있으면 전체 취소")

    sub = command(commands, "export", "CSV로 내보내기 (기간 조건 필수)", cmd_export)
    sub.add_argument("--out", type=Path, required=True, metavar="CSV", help="저장할 CSV 파일")
    add_month(sub, required=False)
    add_period(sub)

    recurring = group("recurring", "반복 내역(월급/월세 등) 관리")
    command(recurring, "add", "반복 내역 등록 (대화형 입력)", cmd_recurring_add)
    command(recurring, "list", "반복 내역 목록", cmd_recurring_list)
    sub = command(recurring, "remove", "반복 내역 삭제 (이미 생성된 거래는 유지)", cmd_recurring_remove)
    sub.add_argument("--id", required=True, help="반복 내역 id")
    add_month(command(recurring, "generate", "특정 월의 거래 자동 생성", cmd_recurring_generate))

    command(commands, "backup", "타임스탬프가 붙은 백업 파일 생성", cmd_backup)
    return parser


# --- 실행 ------------------------------------------------------------------------

@log_execution
def dispatch(args: argparse.Namespace) -> None:
    logger.info("COMMAND %s", args.handler.__name__)
    args.handler(BudgetService(args.data_dir), args)


@handle_errors
def run(args: argparse.Namespace) -> int:
    args.data_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(args.data_dir / "app.log", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        dispatch(args)
    finally:
        logger.removeHandler(handler)
        handler.close()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")  # 콘솔이 표현 못 하는 문자 때문에 멈추지 않게
    raw = sys.argv[1:] if argv is None else argv
    # 표준 표기는 --limit이지만 과제 본문의 -limit 표기도 받아준다.
    normalized = ["-" + a if re.fullmatch(r"-[a-z]{2,}(-[a-z]+)*", a) else a for a in raw]
    return run(build_parser().parse_args(normalized))
