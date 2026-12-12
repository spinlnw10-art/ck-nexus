"""Guarded Terse codec bridge for integrations/terse/adapter.py.

Upstream: https://github.com/inth3shadows/terse
Upstream license: MIT. No upstream implementation is vendored.

Bind compress/decompress to a reviewed, pinned upstream codec through local
callables accepting and returning JSON-compatible values. No upstream Python
import path is assumed here. The upstream package is not a CI dependency.

Disabled by default. This module performs no network, filesystem, subprocess,
installation, or logging operations. Injected callables are trusted executable
code: callers must approve their provenance and enforce their isolation.
Only use stateless lossless codec functions, not proxy/diff/lossy policies.
Core retains admission and execution authority. Limits bound serialized data,
not CPU or memory inside an injected codec; use Core worker limits as needed.

Savings are UTF-8 bytes, NOT measured tokens. A consumer must understand Terse's
format before enabling this bridge. Keep the original authoritative tool result
outside this presentation adapter; do not compress audit or approval records.
"""

from dataclasses import dataclass
import json
from typing import Callable


@dataclass(frozen=True)
class Result:
    text: str
    changed: bool
    reason: str


def _constant(value: str) -> None:
    raise ValueError('Non-finite JSON constant')


def _pairs(items: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('Duplicate JSON key')
        result[key] = value
    return result


def _load(text: str) -> object:
    return json.loads(text, parse_constant=_constant, object_pairs_hook=_pairs)


def _dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(',', ':'))


class TerseAdapter:
    """An opt-in presentation transform; never invokes a codec by default."""

    def __init__(
        self,
        *,
        compress: Callable[[object], object] | None = None,
        decompress: Callable[[object], object] | None = None,
        enabled: bool = False,
        max_bytes: int = 1_000_000,
    ) -> None:
        if type(enabled) is not bool:
            raise TypeError('enabled must be bool')
        if type(max_bytes) is not int or max_bytes < 1:
            raise ValueError('max_bytes must be a positive integer')
        if compress is not None and not callable(compress):
            raise TypeError('compress must be callable')
        if decompress is not None and not callable(decompress):
            raise TypeError('decompress must be callable')
        self._compress = compress
        self._decompress = decompress
        self._enabled = enabled
        self._max_bytes = max_bytes

    def compact(self, text: str) -> Result:
        """Return the exact input on disabled, invalid, unsafe, or larger output.

        Round-trip comparison uses canonical JSON, preserving JSON scalar types
        (including bool versus integer), but not whitespace or object key order.
        No claim of byte-exact reconstruction of the original JSON text is made.
        """
        if not isinstance(text, str):
            raise TypeError('text must be str')
        if not self._enabled:
            return Result(text, False, 'disabled')
        if self._compress is None or self._decompress is None:
            return Result(text, False, 'codec_unconfigured')
        try:
            # Cheap character bound before allocating the UTF-8 representation.
            if len(text) > self._max_bytes:
                return Result(text, False, 'input_too_large')
            original_size = len(text.encode('utf-8'))
            if original_size > self._max_bytes:
                return Result(text, False, 'input_too_large')
            value = _load(text)
            expected = _dump(value)
            # Capture expected BEFORE calling a potentially mutating encoder.
            encoded = _dump(self._compress(value))
            encoded_size = len(encoded.encode('utf-8'))
            if encoded_size > self._max_bytes:
                return Result(text, False, 'output_too_large')
            # Check the serialized representation, not an encoder-owned object.
            restored = self._decompress(_load(encoded))
            if _dump(restored) != expected:
                return Result(text, False, 'round_trip_failed')
            if encoded_size >= original_size:
                return Result(text, False, 'not_smaller')
            return Result(encoded, True, 'smaller_verified')
        except Exception:
            # Fail closed without including payloads or exception details.
            return Result(text, False, 'codec_or_json_error')
