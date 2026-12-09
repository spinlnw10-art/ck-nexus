from __future__ import annotations

from dataclasses import dataclass


# Not frozen: Starlette clears ``exc.__traceback__`` after handling a request, and a
# frozen dataclass rejects that assignment (Starlette >= 1.10 raises TypeError here).
# Exceptions must stay mutable for traceback bookkeeping; immutability is enforced by
# the call sites instead.
@dataclass(slots=True)
class GatewayError(Exception):
    code: str
    message: str
    status_code: int
    retryable: bool = False

    def public(self, correlation_id: str) -> dict[str, object]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "correlation_id": correlation_id,
                "retryable": self.retryable,
            }
        }
