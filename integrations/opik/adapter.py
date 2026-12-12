"""Governed Opik trace-summary export for Python 3.11+.

File: integrations/opik/adapter.py
Upstream: https://github.com/comet-ml/opik
Upstream license: Apache-2.0. No upstream implementation is vendored.

api_url is the explicitly approved Opik API root, e.g. an HTTPS deployment's
/opik/api or /api URL. Uses POST /v1/private/traces. Verify compatibility with
the target server before activation; offline tests do not verify its API.

No transport is provided and no I/O occurs on import or construction. A trusted
host transport must implement transport(request, timeout) -> HTTP status int,
attach broker-managed authentication, enforce egress policy, disable redirects,
and avoid logging payloads or credentials. It must not retry writes implicitly.
The approval callback must bind the complete immutable request to Core policy,
including permission, approval and idempotency checks. Neither callback results
nor HTTP acceptance constitute independent verification or release evidence.

Only summaries are exported: no prompts, outputs, metadata or environment data.
Names may still be sensitive; Core must approve their disclosure. The caller
supplies a stable UUIDv7 trace ID for correlation and governed reconciliation.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from typing import Callable
from urllib.parse import urlsplit
from uuid import UUID


@dataclass(frozen=True)
class Request:
    method: str
    url: str
    headers: tuple[tuple[str, str], ...]
    body: bytes


class ExportError(RuntimeError):
    """Export failed; do not assume the remote write did not occur."""


def _text(value: str, label: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 256
        or any(ord(c) < 32 or ord(c) == 127 for c in value)
    ):
        raise ValueError(f'invalid {label}')
    return value


def _timestamp(value: datetime) -> str:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError('timestamps must be timezone-aware datetimes')
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


class OpikAdapter:
    def __init__(
        self,
        api_url: str,
        project: str,
        workspace: str,
        *,
        enabled: bool = False,
        transport: Callable[[Request, float], int] | None = None,
        approve: Callable[[Request], bool] | None = None,
        timeout: float = 10.0,
    ) -> None:
        if not isinstance(api_url, str) or any(c.isspace() for c in api_url):
            raise ValueError('invalid API URL')
        parsed = urlsplit(api_url)
        if (
            parsed.scheme != 'https'
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or '%' in parsed.netloc
            or any(ord(c) < 32 or ord(c) == 127 for c in api_url)
        ):
            raise ValueError('API URL must be an explicit HTTPS root without credentials')
        parsed.port  # Validate an explicitly supplied port.
        if not math.isfinite(timeout) or not 0 < timeout <= 60:
            raise ValueError('timeout must be finite and in (0, 60] seconds')
        self._url = api_url.rstrip('/') + '/v1/private/traces'
        self._project = _text(project, 'project')
        self._workspace = _text(workspace, 'workspace')
        self._enabled = enabled is True
        self._transport = transport
        self._approve = approve
        self._timeout = float(timeout)

    def record_trace(
        self,
        *,
        trace_id: str,
        name: str,
        start_time: datetime,
        end_time: datetime,
    ) -> str:
        """Export one completed trace summary; return its ID on HTTP acceptance.

        Core must independently reconcile remote state, particularly after a
        timeout. This adapter performs no retries or local evidence writes.
        """
        if not self._enabled:
            raise PermissionError('Opik export is disabled')
        if self._transport is None or self._approve is None:
            raise PermissionError('a trusted transport and Core approval hook are required')
        identifier = UUID(trace_id)
        if identifier.version != 7:
            raise ValueError('trace_id must be a UUIDv7')
        start = _timestamp(start_time)
        end = _timestamp(end_time)
        if end_time < start_time:
            raise ValueError('end_time precedes start_time')
        body = json.dumps(
            {
                'id': str(identifier),
                'project_name': self._project,
                'name': _text(name, 'trace name'),
                'start_time': start,
                'end_time': end,
            },
            ensure_ascii=True,
            allow_nan=False,
            separators=(',', ':'),
        ).encode('utf-8')
        request = Request(
            'POST',
            self._url,
            (('Content-Type', 'application/json'), ('Comet-Workspace', self._workspace)),
            body,
        )
        if self._approve(request) is not True:
            raise PermissionError('Core did not approve this export')
        try:
            status = self._transport(request, self._timeout)
        except Exception:
            raise ExportError('transport failed; remote outcome is unknown') from None
        if type(status) is not int or not 200 <= status < 300:
            raise ExportError('Opik did not return a successful HTTP status')
        return str(identifier)
