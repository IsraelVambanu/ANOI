from __future__ import annotations

from typing import Any, Optional


class ApiError(Exception):
    status = 400
    code = "pedido_invalido"

    def __init__(self, message: str, details: Optional[Any] = None, status: Optional[int] = None, code: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.details = details
        if status:
            self.status = status
        if code:
            self.code = code


class NotFoundError(ApiError):
    status, code = 404, "nao_encontrado"


class UnauthorizedError(ApiError):
    status, code = 401, "nao_autorizado"
