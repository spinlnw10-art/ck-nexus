"""Offline tests; save as tests/test_mcp_gateway_registry_adapter.py."""

from unittest.mock import Mock

import pytest

from integrations.mcp_gateway_registry.adapter import AdapterError, RegistryAdapter


# These are test fixture routes, not claims about upstream API paths.
def make_adapter(**overrides):
    transport = Mock(return_value=b'{"servers": [{"name": "example"}]}')
    authorize = Mock(return_value=True)
    audit = Mock()
    options = dict(
        base_url='https://registry.example',
        discovery_path='/fixture/servers',
        search_path='/fixture/search',
        search_parameter='q',
        transport=transport,
        authorize=authorize,
        audit=audit,
    )
    options.update(overrides)
    return RegistryAdapter(**options), transport, authorize, audit


def test_default_disabled_even_with_transport():
    client, transport, authorize, audit = make_adapter()
    with pytest.raises(AdapterError, match='network disabled'):
        client.discover()
    transport.assert_not_called()
    authorize.assert_not_called()
    audit.assert_not_called()


def test_discovery_and_encoded_search():
    client, transport, authorize, audit = make_adapter(allow_network=True)
    assert client.discover() == {'servers': [{'name': 'example'}]}
    assert client.search('git & docs') == {'servers': [{'name': 'example'}]}
    expected = 'https://registry.example/fixture/search?q=git+%26+docs'
    authorize.assert_called_with('search', expected)
    transport.assert_called_with(expected, timeout=10.0, max_bytes=1_048_576)
    assert audit.call_args_list[-1].args == ('search', 'succeeded')


@pytest.mark.parametrize('decision', [False, None, 1, 'approved'])
def test_policy_requires_literal_true(decision):
    policy = Mock(return_value=decision)
    client, transport, _, audit = make_adapter(
        allow_network=True, authorize=policy
    )
    with pytest.raises(AdapterError, match='authorization denied'):
        client.discover()
    transport.assert_not_called()
    audit.assert_called_once_with('discover', 'denied')


@pytest.mark.parametrize('missing', ['transport', 'authorize', 'audit'])
def test_missing_host_services_fail_closed(missing):
    client, transport, _, _ = make_adapter(
        allow_network=True, **{missing: None}
    )
    with pytest.raises(AdapterError, match='are required'):
        client.discover()
    transport.assert_not_called()


def test_audit_failure_prevents_io():
    client, transport, _, _ = make_adapter(
        allow_network=True, audit=Mock(side_effect=OSError('unavailable'))
    )
    with pytest.raises(AdapterError, match='audit unavailable'):
        client.discover()
    transport.assert_not_called()


@pytest.mark.parametrize('payload', [
    b'not json', b'<html>login</html>', b'null', b'42', b'{"x": NaN}',
    b'\xff', b'x' * 101,
])
def test_invalid_or_oversized_response(payload):
    client, transport, _, audit = make_adapter(allow_network=True, max_bytes=100)
    transport.return_value = payload
    with pytest.raises(AdapterError, match='registry request failed'):
        client.discover()
    audit.assert_called_with('discover', 'failed')


def test_transport_error_is_redacted():
    client, transport, _, _ = make_adapter(allow_network=True)
    transport.side_effect = OSError('sensitive transport diagnostics')
    with pytest.raises(AdapterError) as exc:
        client.discover()
    assert str(exc.value) == 'registry request failed'
    assert exc.value.__suppress_context__ is True


@pytest.mark.parametrize('origin', [
    'http://registry.example', 'https://user:pass@registry.example',
    'https://registry.example/path', 'https://registry.example?x=1',
    'https://registry.example/#fragment', 'https://registry.example:bad',
])
def test_invalid_origins(origin):
    with pytest.raises(ValueError):
        make_adapter(base_url=origin)


@pytest.mark.parametrize('path', [
    '//elsewhere.example/path', '/a/../b', '/a%2fb', '/a?q=1',
    '/a#fragment', 'https://elsewhere.example/a',
])
def test_paths_cannot_override_origin(path):
    with pytest.raises(ValueError):
        make_adapter(discovery_path=path)


def test_discovered_urls_are_not_followed():
    client, transport, _, _ = make_adapter(allow_network=True)
    transport.return_value = b'{"url": "http://127.0.0.1/private"}'
    assert client.discover()['url'] == 'http://127.0.0.1/private'
    assert transport.call_count == 1


@pytest.mark.parametrize('query', ['', '   ', 'x' * 2049, None])
def test_invalid_queries_never_reach_transport(query):
    client, transport, _, _ = make_adapter(allow_network=True)
    with pytest.raises(ValueError):
        client.search(query)
    transport.assert_not_called()
