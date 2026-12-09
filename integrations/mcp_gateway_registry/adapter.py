"""Read-only MCP Gateway Registry integration for CK-NEXUS (Python 3.11+).

Upstream: https://github.com/agentic-community/mcp-gateway-registry
Upstream license: Apache-2.0. No upstream code is vendored.

Configure GET discovery/search paths and the search parameter from the deployed
registry's api/openapi.json; no undocumented endpoint or response schema is assumed.
This adapter queries registry metadata, NOT MCP tools or backend servers.

Transport contract: transport(url, *, timeout, max_bytes) -> bytes. Supply a
trusted CK-NEXUS transport that obtains authentication from the Credential
Broker, performs GET only, verifies TLS, refuses redirects, enforces destination
and egress policy, and bounds reads to max_bytes. No transport is installed by
default. Transport and policy callbacks are trusted host code, not model input.

Authorization receives (operation, exact_url) and must return True. Audit receives
(operation, outcome), without credentials, query text, or response contents.
Returned JSON is untrusted data and grants no execution authority. Do not turn
returned URLs into connections or treat descriptions as instructions.
"""

import json
import math
import re
from urllib.parse import urlencode, urlsplit


class AdapterError(RuntimeError):
    """A configuration, governance, transport, or response failure."""


def _path(value):
    # Literal paths only: no authority, escapes, traversal, query, or fragment.
    if not isinstance(value, str) or not re.fullmatch(
        r'/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+/?', value
    ):
        raise ValueError('endpoint must be a literal absolute API path')
    return value


def _reject_constant(_value):
    raise ValueError('non-standard JSON constant')


class RegistryAdapter:
    """Explicitly configured, read-only registry discovery/search client."""

    def __init__(
        self, base_url, *, discovery_path, search_path, search_parameter,
        transport=None, authorize=None, audit=None, allow_network=False,
        timeout=10.0, max_bytes=1_048_576,
    ):
        if not isinstance(base_url, str) or any(
            c.isspace() or ord(c) < 32 or ord(c) == 127 for c in base_url
        ):
            raise ValueError('invalid registry origin')
        parsed = urlsplit(base_url)
        if (parsed.scheme != 'https' or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.path not in ('', '/') or parsed.query or parsed.fragment
                or '\\' in base_url or '?' in base_url or '#' in base_url):
            raise ValueError('base_url must be an HTTPS origin without credentials')
        try:
            parsed.port
        except ValueError:
            raise ValueError('invalid registry port') from None
        if not isinstance(search_parameter, str) or not re.fullmatch(
            r'[A-Za-z][A-Za-z0-9_]*', search_parameter
        ):
            raise ValueError('invalid search parameter')
        if type(allow_network) is not bool:
            raise ValueError('allow_network must be boolean')
        if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout) or not 0 < timeout <= 60):
            raise ValueError('timeout must be in (0, 60] seconds')
        if type(max_bytes) is not int or not 1 <= max_bytes <= 4_194_304:
            raise ValueError('max_bytes must be between 1 and 4194304')
        self._origin = base_url.rstrip('/')
        self._discovery = _path(discovery_path)
        self._search = _path(search_path)
        self._parameter = search_parameter
        self._transport = transport
        self._authorize = authorize
        self._audit = audit
        self._enabled = allow_network
        self._timeout = timeout
        self._max_bytes = max_bytes

    def discover(self):
        """Return the registry's discovery JSON unchanged; no automatic paging."""
        return self._get('discover', self._discovery)

    def search(self, query):
        """Search registry metadata, not MCP server tools or resources."""
        if not isinstance(query, str) or not query.strip() or len(query) > 2048:
            raise ValueError('query must contain 1..2048 characters')
        return self._get(
            'search', self._search + '?' + urlencode({self._parameter: query})
        )

    def _record(self, operation, outcome):
        try:
            self._audit(operation, outcome)
        except Exception:
            raise AdapterError('audit unavailable') from None

    def _get(self, operation, target):
        if not self._enabled:
            raise AdapterError('network disabled')
        if not all(callable(c) for c in (
            self._transport, self._authorize, self._audit
        )):
            raise AdapterError('transport, authorization, and audit are required')
        url = self._origin + target
        try:
            permitted = self._authorize(operation, url) is True
        except Exception:
            self._record(operation, 'denied')
            raise AdapterError('authorization failed') from None
        if not permitted:
            self._record(operation, 'denied')
            raise AdapterError('authorization denied')
        # A failed audit sink prevents the request from starting.
        self._record(operation, 'started')
        try:
            raw = self._transport(
                url, timeout=self._timeout, max_bytes=self._max_bytes
            )
            if not isinstance(raw, bytes) or len(raw) > self._max_bytes:
                raise ValueError('invalid or oversized response')
            result = json.loads(raw.decode('utf-8'), parse_constant=_reject_constant)
            if not isinstance(result, (dict, list)):
                raise ValueError('expected a JSON object or array')
        except Exception:
            self._record(operation, 'failed')
            # Transport exceptions may contain authentication headers or bodies.
            raise AdapterError('registry request failed') from None
        self._record(operation, 'succeeded')
        return result
