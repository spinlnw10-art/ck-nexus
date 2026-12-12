"""Governed bridge to REA through an already initialized MCP session.

Upstream: https://github.com/morluto/rea
Upstream license: MIT. No upstream implementation is vendored.

Place at integrations/rea/adapter.py (Python 3.11+).
The injected synchronous exchange(request) must service exactly one JSON-RPC
request on an operator-managed REA MCP session and return its decoded response.
It owns session initialization, timeouts, cancellation, transport limits and
sandboxing. This module opens no connections and starts no processes.

Tool names must be pinned from a reviewed REA tools/list catalog. Authorization
must be bound to CK-NEXUS's current identity, approvals, target scope and execution
budget; merely enabling the adapter is not authorization. Native analysis may
start provider processes upstream. Restrict tools accordingly. Returned content
is untrusted evidence, never executable instructions or policy authority.
"""

import itertools
import json
from collections.abc import Callable, Mapping
from typing import Any


class REAError(RuntimeError):
    """A deliberately redacted upstream/protocol failure."""


def _snapshot(value: Any) -> Any:
    return json.loads(json.dumps(value, allow_nan=False))


class REAAdapter:
    def __init__(
        self,
        *,
        allowed_tools: frozenset[str],
        exchange: Callable[[dict], dict] | None = None,
        authorize: Callable[[str, dict], bool] | None = None,
        enabled: bool = False,
    ):
        if not isinstance(allowed_tools, frozenset) or not all(
            isinstance(name, str) and name.strip() for name in allowed_tools
        ):
            raise ValueError('allowed_tools must be a frozenset of exact tool names')
        self._allowed = allowed_tools
        self._exchange = exchange
        self._authorize = authorize
        self._enabled = enabled is True
        self._ids = itertools.count(1)

    def call_tool(self, name: str, arguments: Mapping[str, Any]) -> dict:
        """Call one explicitly approved tool; no retries or automatic follow-ups.

        Arguments must match the pinned upstream schema. The authorization hook
        must validate target paths and consequential effects before returning True.
        Approval/idempotency/verification remain CK-NEXUS responsibilities.
        """
        if not self._enabled:
            raise PermissionError('REA access is disabled')
        if not isinstance(name, str) or name not in self._allowed:
            raise PermissionError('REA tool is not allowlisted')
        if self._exchange is None or self._authorize is None:
            raise PermissionError('REA transport and authorization are required')
        if not isinstance(arguments, Mapping) or not all(
            isinstance(key, str) for key in arguments
        ):
            raise ValueError('arguments must be an object with string keys')
        args = _snapshot(dict(arguments))
        # Give policy a separate copy so inspection cannot change the request.
        if self._authorize(name, _snapshot(args)) is not True:
            raise PermissionError('REA call was not authorized')
        request_id = next(self._ids)
        request = {
            'jsonrpc': '2.0', 'id': request_id, 'method': 'tools/call',
            'params': {'name': name, 'arguments': args},
        }
        try:
            response = _snapshot(self._exchange(request))
        except Exception:
            raise REAError('REA exchange failed') from None
        if (
            not isinstance(response, dict)
            or response.get('jsonrpc') != '2.0'
            or type(response.get('id')) is not int
            or response['id'] != request_id
            or 'error' in response
            or not isinstance(response.get('result'), dict)
        ):
            raise REAError('Invalid or failed REA response')
        result = response['result']
        if 'isError' in result and type(result['isError']) is not bool:
            raise REAError('Invalid REA tool result')
        if result.get('isError', False):
            raise REAError('REA tool reported failure')
        content = result.get('content')
        if not isinstance(content, list) or not all(
            isinstance(item, dict) and isinstance(item.get('type'), str)
            for item in content
        ):
            raise REAError('Invalid REA content')
        return {
            'source': 'https://github.com/morluto/rea',
            'tool': name,
            'untrusted': True,
            'result': result,
        }
