"""사용자에게 '원인 + 해결 힌트'로 보여줄 예외들."""


class AppError(Exception):
    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(AppError):
    """입력값이 규칙에 맞지 않음."""


class NotFoundError(AppError):
    """요청한 데이터가 없음."""


class DataFileError(AppError):
    """저장 파일이나 CSV 파일을 읽을 수 없음."""
