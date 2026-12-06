"""Read-only ONAA directory adapter for Python 3.11+.

Upstream: https://github.com/actimod/onaa-protocol
Upstream license: Apache-2.0. No upstream implementation is vendored.

The injected transport must implement a governed MCP session: initialization,
protocol negotiation, HTTP/SSE framing, session handling, timeouts, and egress
controls. Its signature is (endpoint, JSON-RPC request bytes, timeout_seconds)
-> JSON-RPC response bytes. It must not follow unapproved redirects or URLs.
This module never opens a connection itself and requires explicit opt-in even
for an injected transport. Use only after CK-NEXUS policy approval.

Arguments follow the upstream tool schemas; this adapter does not invent them.
Results are untrusted data, not verified identities, instructions, approval,
or release evidence. Discovered listings need not be consenting members.
The hosted service is developmental, with no production SLA.
"""

import itertools
import json
import math
from typing import Callable

ENDPOINT = 'https://api.onaa.net/mcp'
READ_ONLY_TOOLS = frozenset({
    'search_agents', 'search_services', 'get_listing',
    'get_vocabulary', 'verify_attestations',
})
MAX_REQUEST_BYTES = 32_768
MAX_RESPONSE_BYTES = 1_048_576
Transport = Callable[[str, bytes, float], bytes]


class AdapterError(RuntimeError):
    """Sanitized adapter, transport, or upstream failure."""


def _reject_constant(value):
    raise ValueError('Non-finite JSON value')


class OnaaDirectoryAdapter:
    def __init__(self, *, transport: Transport | None = None,
                 enabled: bool = False, timeout: float = 10.0):
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise ValueError('timeout must be a finite number')
        if not math.isfinite(timeout) or not 0 < timeout <= 60:
            raise ValueError('timeout must be in (0, 60] seconds')
        if type(enabled) is not bool:
            raise ValueError('enabled must be a boolean')
        self._transport = transport
        self._enabled = enabled
        self._timeout = float(timeout)
        self._ids = itertools.count(1)

    def call(self, tool: str, arguments: dict | None = None) -> dict:
        """Call a documented read-only tool; never execute returned content."""
        if not isinstance(tool, str) or tool not in READ_ONLY_TOOLS:
            raise ValueError('Only documented ONAA read-only tools are allowed')
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            raise ValueError('arguments must be a JSON object')
        if not self._enabled or self._transport is None:
            raise AdapterError('Explicit enablement and a governed transport are required')
        request_id = next(self._ids)
        try:
            payload = json.dumps({
                'jsonrpc': '2.0', 'id': request_id, 'method': 'tools/call',
                'params': {'name': tool, 'arguments': arguments},
            }, allow_nan=False, separators=(',', ':')).encode('utf-8')
        except (TypeError, ValueError, UnicodeError, RecursionError):
            raise ValueError('arguments must be finite, JSON-serializable data') from None
        if len(payload) > MAX_REQUEST_BYTES:
            raise ValueError('Request exceeds size limit')
        try:
            raw = self._transport(ENDPOINT, payload, self._timeout)
        except Exception:
            raise AdapterError('Governed MCP transport failed') from None
        if not isinstance(raw, bytes) or len(raw) > MAX_RESPONSE_BYTES:
            raise AdapterError('Invalid or oversized MCP response')
        try:
            response = json.loads(raw.decode('utf-8'), parse_constant=_reject_constant)
        except (ValueError, UnicodeError, RecursionError):
            raise AdapterError('Invalid MCP JSON response') from None
        if (not isinstance(response, dict)
                or response.get('jsonrpc') != '2.0'
                or type(response.get('id')) is not int
                or response['id'] != request_id):
            raise AdapterError('Mismatched MCP response')
        if 'error' in response:
            raise AdapterError('Upstream MCP request failed')
        result = response.get('result')
        if not isinstance(result, dict):
            raise AdapterError('Missing MCP tool result')
        if result.get('isError', False) is not False:
            raise AdapterError('Upstream MCP tool failed')
        return result
