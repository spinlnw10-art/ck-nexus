from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import unquote, urljoin, urlsplit

from .config import RoutePolicy
from .errors import GatewayError

_FORBIDDEN_PATH_CHARS = ("\\", "%", "\x00", ";", "?", "#")


def validate_request_path(path: str) -> str:
    """Reject paths that could be re-normalised to escape a route prefix.

    ``path`` is the ASGI path, already percent-decoded once by the server. Any remaining
    ``%`` means double encoding; backslashes, ``;`` matrix params, ``?`` query and ``#``
    fragment delimiters, control characters, empty segments and dot-segments are refused
    instead of normalised so that the path authorised by the route policy is byte-for-byte
    the path sent upstream.
    """
    if not path.startswith("/"):
        raise GatewayError("BAD_PATH", "Request path is not allowed.", 400)
    if any(ch in path for ch in _FORBIDDEN_PATH_CHARS) or any(ord(ch) < 0x20 for ch in path):
        raise GatewayError("BAD_PATH", "Request path is not allowed.", 400)
    segments = path[1:].split("/")
    for index, segment in enumerate(segments):
        decoded = unquote(segment)
        if decoded in {".", ".."} or (segment == "" and index != len(segments) - 1):
            raise GatewayError("BAD_PATH", "Request path is not allowed.", 400)
    return path


def _within_prefix(path: str, prefix: str) -> bool:
    prefix = prefix.rstrip("/")
    return path == prefix or path.startswith(prefix + "/")


@dataclass(frozen=True, slots=True)
class RouteMatch:
    policy: RoutePolicy
    upstream_base: str

    def target_url(self, request_path: str) -> str:
        base = self.upstream_base.rstrip("/") + "/"
        relative = request_path.lstrip("/")
        target = urljoin(base, relative)
        parsed_base = urlsplit(base)
        parsed_target = urlsplit(target)
        if (
            parsed_target.scheme not in {"http", "https"}
            or parsed_target.hostname != parsed_base.hostname
            or parsed_target.port != parsed_base.port
            or parsed_target.username
            or parsed_target.password
            or not _within_prefix(
                parsed_target.path,
                parsed_base.path.rstrip("/") + self.policy.path_prefix,
            )
        ):
            raise GatewayError("UPSTREAM_BLOCKED", "Unsafe upstream target was blocked.", 502)
        return target


class RouteRegistry:
    def __init__(self, routes: tuple[RoutePolicy, ...], upstreams: dict[str, str]) -> None:
        self._routes = routes
        self._upstreams = dict(upstreams)

    def match(self, path: str, method: str) -> RouteMatch:
        method = method.upper()
        candidates = [
            route
            for route in self._routes
            if path == route.path_prefix or path.startswith(route.path_prefix.rstrip("/") + "/")
        ]
        candidates.sort(key=lambda item: len(item.path_prefix), reverse=True)
        if candidates:
            # Unknown routes stay 404; anything under a known prefix must be canonical.
            validate_request_path(path)
        for route in candidates:
            if method in route.methods:
                return RouteMatch(route, self._upstreams[route.upstream])
        raise GatewayError("ROUTE_NOT_FOUND", "No gateway route matches this request.", 404)
