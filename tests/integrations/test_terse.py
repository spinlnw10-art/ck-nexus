"""Offline tests for tests/test_terse_adapter.py; no upstream dependency."""

import json

import pytest

from integrations.terse.adapter import TerseAdapter


# These are test doubles, not claims about the upstream codec's wire format.
def pack(value):
    return [row['repeated_column_name'] for row in value]


def unpack(value):
    return [{'repeated_column_name': item} for item in value]


TEXT = json.dumps([{'repeated_column_name': i} for i in range(5)], indent=2)


def test_disabled_never_invokes_codec():
    def forbidden(_):
        raise AssertionError('codec must not run')

    result = TerseAdapter(compress=forbidden, decompress=forbidden).compact(TEXT)
    assert result.text == TEXT
    assert result.reason == 'disabled'
    assert not result.changed


def test_unconfigured_is_passthrough():
    result = TerseAdapter(enabled=True).compact(TEXT)
    assert result.text == TEXT
    assert result.reason == 'codec_unconfigured'


def test_verified_smaller_output():
    result = TerseAdapter(enabled=True, compress=pack, decompress=unpack).compact(TEXT)
    assert result.changed
    assert result.text == '[0,1,2,3,4]'
    assert unpack(json.loads(result.text)) == json.loads(TEXT)
    assert len(result.text.encode()) < len(TEXT.encode())


def test_corruption_is_rejected():
    result = TerseAdapter(enabled=True, compress=pack, decompress=lambda _: []).compact(TEXT)
    assert result.text == TEXT
    assert result.reason == 'round_trip_failed'


def test_bool_is_not_integer():
    result = TerseAdapter(enabled=True, compress=lambda _: 1,
                          decompress=lambda _: 1).compact('true')
    assert result.text == 'true'
    assert result.reason == 'round_trip_failed'


def test_encoder_mutation_does_not_defeat_gate():
    def mutate(value):
        value.clear()
        return value

    result = TerseAdapter(enabled=True, compress=mutate,
                          decompress=lambda x: x).compact(TEXT)
    assert result.reason == 'round_trip_failed'
    assert result.text == TEXT


def test_growth_is_rejected():
    result = TerseAdapter(enabled=True, compress=lambda x: {'wrapper': x},
                          decompress=lambda x: x['wrapper']).compact('1')
    assert result.reason == 'not_smaller'
    assert result.text == '1'


@pytest.mark.parametrize('text', ['not json', '{"x":1,"x":2}', 'NaN', 'Infinity'])
def test_invalid_or_ambiguous_json_never_reaches_codec(text):
    calls = []
    adapter = TerseAdapter(enabled=True, compress=lambda x: calls.append(x),
                           decompress=lambda x: x)
    result = adapter.compact(text)
    assert result.text == text
    assert result.reason == 'codec_or_json_error'
    assert calls == []


def test_utf8_input_limit():
    calls = []
    adapter = TerseAdapter(enabled=True, max_bytes=4,
                           compress=lambda x: calls.append(x), decompress=lambda x: x)
    result = adapter.compact('"éé"')
    assert result.reason == 'input_too_large'
    assert calls == []


def test_output_limit():
    adapter = TerseAdapter(enabled=True, max_bytes=10,
                           compress=lambda _: 'x' * 20, decompress=lambda x: x)
    assert adapter.compact('1').reason == 'output_too_large'


def test_exception_details_not_exposed():
    def broken(_):
        raise RuntimeError('sensitive payload details')

    result = TerseAdapter(enabled=True, compress=broken,
                          decompress=lambda x: x).compact(TEXT)
    assert result.reason == 'codec_or_json_error'
    assert result.text == TEXT
    assert 'sensitive' not in repr(result)


@pytest.mark.parametrize('limit', [0, -1, True, 1.5])
def test_invalid_limits(limit):
    with pytest.raises(ValueError):
        TerseAdapter(max_bytes=limit)
