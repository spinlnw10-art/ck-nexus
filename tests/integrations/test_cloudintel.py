"""Save as tests/test_cloudintel_adapter.py. All transports are offline fakes."""

from datetime import date, datetime
import json
from uuid import uuid4

import pytest

from integrations.cloudintel.adapter import CloudIntelClient, CloudIntelError


DAY = date(2024, 2, 29)


@pytest.fixture
def credentials():
    # Ephemeral dummy values, never a provider credential.
    return {'api_key': uuid4().hex, 'email': 'tester@example.invalid'}


def test_default_denies_even_with_transport(credentials):
    calls = []
    client = CloudIntelClient(transport=lambda *a, **k: calls.append(a))
    with pytest.raises(PermissionError):
        client.fetch(DAY, **credentials)
    assert calls == []


def test_explicit_opt_in_still_requires_transport(credentials):
    with pytest.raises(CloudIntelError, match='approved transport'):
        CloudIntelClient(allow_network=True).fetch(DAY, **credentials)


def test_request_and_untrusted_evidence(credentials):
    calls = []
    payload = {'observations': ['192.0.2.1', '2001:db8::1']}

    def transport(request, *, timeout, max_bytes):
        calls.append(request)
        assert request.full_url == (
            'https://api.cloudintel.info/v1/maliciousip?date=02-29-2024')
        assert request.get_method() == 'GET'
        headers = {k.lower(): v for k, v in request.header_items()}
        assert headers['x-api-key'] == credentials['api_key']
        assert headers['x-email'] == credentials['email']
        assert headers['accept'] == 'application/json'
        assert timeout == 3.0
        assert max_bytes == 1024
        return json.dumps(payload).encode()

    result = CloudIntelClient(allow_network=True, transport=transport,
                             timeout=3, max_bytes=1024).fetch(DAY, **credentials)
    assert len(calls) == 1
    assert result.payload == payload
    assert result.requested_date == '2024-02-29'
    assert credentials['api_key'] not in repr(result)
    assert credentials['email'] not in repr(result)


@pytest.mark.parametrize('raw', [b'not json', b'null', b'42', b'"text"',
                                 b'{"x": NaN}', b'[Infinity]', b'\xff'])
def test_rejects_invalid_or_scalar_payloads(raw, credentials):
    client = CloudIntelClient(allow_network=True,
                             transport=lambda *a, **k: raw)
    with pytest.raises(CloudIntelError):
        client.fetch(DAY, **credentials)


def test_array_payload_is_preserved(credentials):
    client = CloudIntelClient(allow_network=True,
                             transport=lambda *a, **k: b'["192.0.2.1"]')
    assert client.fetch(DAY, **credentials).payload == ['192.0.2.1']


@pytest.mark.parametrize('raw', [b' ' * 9, '[]'])
def test_transport_type_and_size_are_checked(raw, credentials):
    client = CloudIntelClient(allow_network=True, max_bytes=8,
                             transport=lambda *a, **k: raw)
    with pytest.raises(CloudIntelError):
        client.fetch(DAY, **credentials)


def test_transport_error_is_sanitized(credentials):
    def transport(*args, **kwargs):
        raise OSError(credentials['api_key'])

    client = CloudIntelClient(allow_network=True, transport=transport)
    with pytest.raises(CloudIntelError) as caught:
        client.fetch(DAY, **credentials)
    assert str(caught.value) == 'CloudIntel transport failed'
    assert credentials['api_key'] not in str(caught.value)
    assert caught.value.__suppress_context__


def test_bad_inputs_do_not_reach_transport(credentials):
    def forbidden(*args, **kwargs):
        pytest.fail('invalid input reached transport')

    client = CloudIntelClient(allow_network=True, transport=forbidden)
    with pytest.raises(ValueError):
        client.fetch(datetime(2024, 2, 29), **credentials)
    with pytest.raises(ValueError):
        client.fetch(DAY, api_key='invalid\r\nheader',
                     email=credentials['email'])
    with pytest.raises(ValueError):
        client.fetch(DAY, api_key='', email=credentials['email'])


@pytest.mark.parametrize('options', [
    {'timeout': 0}, {'timeout': float('inf')}, {'timeout': float('nan')},
    {'max_bytes': 0}, {'max_bytes': 16777217}, {'max_bytes': True},
    {'allow_network': 'yes'}, {'transport': 42},
])
def test_invalid_configuration(options):
    with pytest.raises(ValueError):
        CloudIntelClient(**options)
