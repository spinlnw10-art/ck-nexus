"""Browser action policy for the capability fabric.

Clean-room implementation. The behaviour required is: every browser action
resolves to one of three decisions -- allowed, approval required, or blocked --
and an unknown action must fail closed (approval required, never allowed).
Nothing in this module is copied from another repository; it is written against
that requirement and the categories CK-NEXUS needs to refuse.

Two supporting pieces live here as well because the policy is useless without
them: redaction of sensitive text before it reaches a log, and a hash-chained
audit trail so a tampered or truncated log can be detected.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

__all__ = [
    "AuditChain",
    "BrowserDecision",
    "PolicyDecision",
    "classify_browser_action",
    "redact",
]


class BrowserDecision(StrEnum):
    ALLOWED = "allowed"
    APPROVAL_REQUIRED = "approval_required"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    decision: BrowserDecision
    action: str
    reason: str

    @property
    def allowed(self) -> bool:
        return self.decision is BrowserDecision.ALLOWED


_SEPARATOR = r"(^|[._\-/ ])"

# A stem may carry a plural or verb inflection before the next separator:
# read_cookies, extract_credentials, submitPayment, typed_password.
_SUFFIX = r"(?:s|es|ed|d|ing)?"


def _names(*words: str) -> re.Pattern[str]:
    body = "|".join(words)
    return re.compile(
        _SEPARATOR + f"({body})" + _SUFFIX + r"([._\-/ ]|$)", re.IGNORECASE
    )


# Refused outright: acting on credential material, defeating a bot/abuse
# control, or moving money. No approval path exists for these.
_BLOCKED = _names(
    "password",
    "passwd",
    "passkey",
    "credential",
    "cookie",
    "token",
    "session_token",
    "refresh_token",
    "access_key",
    "private_key",
    "secret",
    "secret_key",
    "api_key",
    "apikey",
    "captcha",
    "otp",
    "totp",
    "2fa",
    "mfa",
    "anti_bot",
    "antibot",
    "stealth",
    "antidetect",
    "fingerprint_spoof",
    "captcha_bypass",
    "proxy_rotate",
    "place_bet",
    "wager",
    "payment",
    "payout",
    "checkout",
    "purchase",
    "transfer",
    "withdraw",
)

# Reversible side effects a human can green-light once.
_APPROVAL = _names(
    "click",
    "type",
    "fill",
    "press",
    "submit",
    "upload",
    "drag",
    "select",
    "scroll_into_view_click",
    "create",
    "update",
    "edit",
    "write",
    "save",
    "delete",
    "remove",
    "send",
    "post",
    "publish",
    "subscribe",
    "install",
    "execute",
    "run",
    "login",
    "signin",
    "sign_in",
)

# Bounded observation with no side effect on the page or an account.
_ALLOWED = _names(
    "navigate",
    "open",
    "goto",
    "read",
    "extract",
    "screenshot",
    "snapshot",
    "scroll",
    "find",
    "query",
    "inspect",
    "wait",
    "hover",
    "focus",
    "observe",
    "status",
    "health",
    "list",
)


def _normalise(action: str) -> str:
    # Split camelCase first so readCookies becomes read_cookies; without this a
    # glued word defeats every stem match and falls through to the allowed set.
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(action or "").strip())
    return re.sub(r"[\s]+", "_", text).lower()


def classify_browser_action(action: str) -> PolicyDecision:
    """Resolve a browser action name to a decision.

    Order matters: a refusal beats an approval request, an approval request
    beats a read, and anything unrecognised requires approval rather than
    being waved through.
    """
    name = _normalise(action)
    if not name:
        return PolicyDecision(BrowserDecision.BLOCKED, name, "empty action")
    if _BLOCKED.search(name):
        return PolicyDecision(
            BrowserDecision.BLOCKED,
            name,
            "credential, evasion or financial capability is never executable",
        )
    if _APPROVAL.search(name):
        return PolicyDecision(
            BrowserDecision.APPROVAL_REQUIRED,
            name,
            "side-effectful action requires human approval",
        )
    if _ALLOWED.search(name):
        return PolicyDecision(BrowserDecision.ALLOWED, name, "bounded observation")
    return PolicyDecision(
        BrowserDecision.APPROVAL_REQUIRED,
        name,
        "unknown action fails closed",
    )


_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bsk-[A-Za-z0-9\-_]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9\-._~+/]{12,}=*"), r"\1 [REDACTED_TOKEN]"),
    (
        # Matches both `token=value` and the JSON shape `"token": "value"`,
        # where a quote sits between the key and the colon.
        re.compile(
            r'(?P<q>["\']?)\b(password|passwd|pwd|secret|token|api[_-]?key|apikey'
            r'|access[_-]?key|refresh[_-]?token|private[_-]?key)(?P=q)'
            r'\s*[=:]\s*(?P<value>"[^"]*"|\'[^\']*\'|\S+)',
            re.IGNORECASE,
        ),
        r"\g<q>\2\g<q>: [REDACTED]",
    ),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
     "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[REDACTED_EMAIL]"),
    (re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{7,}\d)(?!\d)"), "[REDACTED_PHONE]"),
)

_MAX_LOG_TEXT = 20_000


def redact(text: Any) -> str:
    """Strip credentials and personal identifiers from text bound for a log."""
    out = "" if text is None else str(text)
    for pattern, replacement in _SECRET_PATTERNS:
        out = pattern.sub(replacement, out)
    return out[:_MAX_LOG_TEXT]


_GENESIS = "0" * 64


class AuditChain:
    """Append-only JSONL log where each entry commits to the previous one."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _previous_hash(self) -> str:
        if not self.path.exists():
            return _GENESIS
        last = ""
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    last = line
        if not last:
            return _GENESIS
        try:
            return str(json.loads(last)["hash"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"audit chain tail is unreadable: {self.path}") from exc

    def append(self, event: str, detail: Any) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "time": int(time.time()),
            "event": str(event),
            "detail": redact(
                detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)
            ),
            "prev_hash": self._previous_hash(),
        }
        payload = json.dumps(entry, ensure_ascii=False, sort_keys=True).encode("utf-8")
        entry["hash"] = hashlib.sha256(payload).hexdigest()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def entries(self) -> Iterable[dict[str, Any]]:
        if not self.path.exists():
            return ()
        rows: list[dict[str, Any]] = []
        with self.path.open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    rows.append(json.loads(line))
        return rows

    def verify(self) -> dict[str, Any]:
        """Return ok=False with the first broken index if the chain is altered."""
        previous = _GENESIS
        count = 0
        for index, row in enumerate(self.entries()):
            stored = row.get("hash", "")
            body = {key: value for key, value in row.items() if key != "hash"}
            if body.get("prev_hash") != previous:
                return {
                    "ok": False,
                    "entries": count,
                    "broken_at": index,
                    "reason": "prev_hash mismatch",
                }
            payload = json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")
            if hashlib.sha256(payload).hexdigest() != stored:
                return {
                    "ok": False,
                    "entries": count,
                    "broken_at": index,
                    "reason": "hash mismatch",
                }
            previous = stored
            count += 1
        return {"ok": True, "entries": count}
