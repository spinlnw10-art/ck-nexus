"""Read-only CloudIntel evidence adapter for Python 3.11+.

Upstream: https://github.com/unknownhad/CloudIntel
Upstream license: MIT. No upstream code or malware is vendored.

Save as integrations/cloudintel/adapter.py. Networking is disabled by default
and there is deliberately no built-in network transport. CK-NEXUS must supply
an approved transport and explicitly enable access after its policy checks.
Credentials must be supplied server-side by the approved credential mechanism.

Transport contract: execute the supplied GET using HTTPS, reject redirects and
non-2xx responses, enforce the timeout and max_bytes while reading, return
response bytes, and never log request headers. Transport code is trusted local
integration code, not something obtained from this feed.

The upstream README does not specify a stable JSON field schema. Preserve a
JSON object or array as untrusted evidence rather than guessing IP fields.
Results are not verified indicators, instructions, or authorization to block.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
import math
from typing import Protocol
from urllib.parse import urlencode
from urllib.request import Request


ENDPOINT = 'https://api.cloudintel.info/v1/maliciousip'


class CloudIntelError(RuntimeError):
    """Sanitized adapter failure; contains no upstream response or credentials."""


class Transport(Protocol):
    def __call__(self, request: Request, *, timeout: float,
                 max_bytes: int) -> bytes: ...


@dataclass(frozen=True)
class Evidence:
    requested_date: str
    source_url: str
    payload: dict | list


def _credential(value: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 4096
            or any(not 33 <= ord(char) <= 126 for char in value)):
        raise ValueError('Credentials must be nonempty printable ASCII without spaces')
    return value


def _reject_constant(value: str) -> None:
    raise ValueError('Nonstandard JSON constant')


class CloudIntelClient:
    """Explicitly opted-in API access; does not implement CK-NEXUS policy."""

    def __init__(self, *, allow_network: bool = False,
                 transport: Transport | None = None,
                 timeout: float = 10.0, max_bytes: int = 4 * 1024 * 1024):
        if type(allow_network) is not bool:
            raise ValueError('allow_network must be a boolean')
        if (type(timeout) not in (int, float) or not math.isfinite(timeout)
                or not 0 < timeout <= 60):
            raise ValueError('timeout must be between zero and 60 seconds')
        if type(max_bytes) is not int or not 0 < max_bytes <= 16 * 1024 * 1024:
            raise ValueError('max_bytes must be between 1 and 16777216')
        if transport is not None and not callable(transport):
            raise ValueError('transport must be callable')
        self._allow_network = allow_network
        self._transport = transport
        self._timeout = float(timeout)
        self._max_bytes = max_bytes

    def fetch(self, day: date, *, api_key: str, email: str) -> Evidence:
        if not self._allow_network:
            raise PermissionError('CloudIntel network access is disabled')
        if self._transport is None:
            raise CloudIntelError('An approved transport is required')
        # Reject datetime subclasses: this endpoint takes a calendar date only.
        if type(day) is not date:
            raise ValueError('day must be a datetime.date')
        api_key = _credential(api_key)
        email = _credential(email)
        formatted = f'{day.month:02d}-{day.day:02d}-{day.year:04d}'
        url = ENDPOINT + '?' + urlencode({'date': formatted})
        request = Request(url, method='GET', headers={
            'Accept': 'application/json',
            'x-api-key': api_key,
            'x-email': email,
        })
        try:
            raw = self._transport(request, timeout=self._timeout,
                                  max_bytes=self._max_bytes)
        except Exception:
            # Never echo transport exceptions: they can contain auth headers.
            raise CloudIntelError('CloudIntel transport failed') from None
        if not isinstance(raw, bytes):
            raise CloudIntelError('Transport must return bytes')
        if len(raw) > self._max_bytes:
            raise CloudIntelError('CloudIntel response exceeds size limit')
        try:
            payload = json.loads(raw.decode('utf-8'),
                                 parse_constant=_reject_constant)
        except (ValueError, RecursionError):
            raise CloudIntelError('CloudIntel returned invalid JSON') from None
        if not isinstance(payload, (dict, list)):
            raise CloudIntelError('CloudIntel JSON must be an object or array')
        return Evidence(day.isoformat(), url, payload)
