"""공통 관심사(예외 처리/실행 로그/시간 측정)를 기능 코드에서 분리하는 데코레이터."""
from __future__ import annotations

import functools
import logging
import sys
import time
from collections.abc import Callable
from typing import ParamSpec, TypeVar

from .errors import AppError

P = ParamSpec("P")
R = TypeVar("R")

logger = logging.getLogger("budget_app")


def print_error(message: str, hint: str = "") -> None:
    print(f"[오류] {message}", file=sys.stderr)
    if hint:
        print(f"[힌트] {hint}", file=sys.stderr)


def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    """예외를 '원인 + 힌트' 출력과 0이 아닌 종료 코드로 바꾼다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except AppError as error:
            print_error(error.message, error.hint)
            return 1
        except EOFError:
            print()
            print_error("입력이 도중에 끝났습니다. 저장하지 않았습니다.", "모든 항목을 입력해 주세요.")
            return 1
        except KeyboardInterrupt:
            print()
            print_error("사용자가 취소했습니다.")
            return 130
        except OSError as error:
            print_error(
                f"파일을 처리할 수 없습니다: {error.strerror or error} ({error.filename or '-'})",
                "경로와 쓰기 권한, 다른 프로그램에서 열려 있는지 확인하세요.",
            )
            return 1
        except Exception as error:  # 마지막 안전망: 스택트레이스를 화면에 노출하지 않는다.
            print_error(f"예상하지 못한 오류입니다: {type(error).__name__}", "데이터 폴더의 app.log를 확인하세요.")
            return 1

    return wrapper


def log_execution(func: Callable[P, R]) -> Callable[P, R]:
    """시작/완료/실패를 로그 파일에 남긴다. 거래 내용(인자)은 기록하지 않는다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        logger.info("START %s", func.__name__)
        try:
            result = func(*args, **kwargs)
        except AppError as error:
            logger.warning("FAIL %s: %s", func.__name__, type(error).__name__)
            raise
        except Exception:
            logger.exception("FAIL %s", func.__name__)
            raise
        logger.info("END %s", func.__name__)
        return result

    return wrapper


def measure_time(func: Callable[P, R]) -> Callable[P, R]:
    """실행 시간을 로그 파일에 남긴다."""

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        started = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            logger.info("TIME %s %.1fms", func.__name__, (time.perf_counter() - started) * 1000)

    return wrapper
