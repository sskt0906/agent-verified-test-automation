"""ERR-01〜ERR-11 に対応するエラー型（05-api-spec.md 第5章）。"""


class AppError(Exception):
    def __init__(self, code: str, message: str, status: int, fields: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.fields = fields or {}

    def to_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, "fields": self.fields}}


def err(code: str, message: str, status: int, fields: dict | None = None) -> AppError:
    return AppError(code, message, status, fields)
