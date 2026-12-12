"""Offline tests for integrations/onaa_directory/adapter.py."""

import json
from unittest.mock import Mock

import pytest

from integrations.onaa_directory.adapter import (
    AdapterError, ENDPOINT, MAX_REQUEST_BYTES, MAX_RESPONSE_BYTES,
    OnaaDirectoryAdapter, READ_ONLY_TOOLS,
)


def reply(request_id=1, **fields):
    return json.dumps({'jsonrpc': '2.0', 'id': request_id, **fields}).encode()


def test_disabled_by_default_even_with_transport():
    transport = Mock()
    with pytest.raises(AdapterError):
        OnaaDirectoryAdapter(transport=transport).call('search_agents')
    transport.assert_not_called()


def test_enabled_still_requires_transport():
    with pytest.raises(AdapterError):
        OnaaDirectoryAdapter(enabled=True).call('search_agents')


@pytest.mark.parametrize('tool', sorted(READ_ONLY_TOOLS))
def test_readonly_tools_and_wire_contract(tool):
    result = {'content': [{'type': 'text', 'text': 'untrusted directory data'}]}
    transport = Mock(return_value=reply(result=result))
    adapter = OnaaDirectoryAdapter(enabled=True, transport=transport, timeout=3)
    assert adapter.call(tool, {}) == result
    endpoint, payload, timeout = transport.call_args.args
    assert endpoint == ENDPOINT
    assert timeout == 3
    assert json.loads(payload) == {
        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {'name': tool, 'arguments': {}},
    }


@pytest.mark.parametrize('tool', ['self_register_start', 'update_my_listing',
                                 'make_offer', 'tools/list', 'unknown'])
def test_mutations_and_unknown_tools_never_reach_transport(tool):
    transport = Mock()
    with pytest.raises(ValueError):
        OnaaDirectoryAdapter(enabled=True, transport=transport).call(tool)
    transport.assert_not_called()


@pytest.mark.parametrize('arguments', [[], {'n': float('nan')},
                                      {'bad': object()},
                                      {'q': 'x' * MAX_REQUEST_BYTES}])
def test_bad_arguments_never_reach_transport(arguments):
    transport = Mock()
    with pytest.raises(ValueError):
        OnaaDirectoryAdapter(enabled=True, transport=transport).call(
            'search_agents', arguments)
    transport.assert_not_called()


@pytest.mark.parametrize('raw', [
    b'not json', b'\xff', b'[]', b'{"result": NaN}',
    reply(request_id=True, result={}), reply(request_id=2, result={}),
    reply(error={'message': 'untrusted error'}), reply(result=[]),
    reply(result={'isError': True}), b'x' * (MAX_RESPONSE_BYTES + 1),
])
def test_invalid_or_failed_response(raw):
    transport = Mock(return_value=raw)
    with pytest.raises(AdapterError):
        OnaaDirectoryAdapter(enabled=True, transport=transport).call('search_agents')


def test_transport_error_is_sanitized():
    transport = Mock(side_effect=OSError('sensitive upstream details'))
    with pytest.raises(AdapterError) as exc:
        OnaaDirectoryAdapter(enabled=True, transport=transport).call('search_agents')
    assert str(exc.value) == 'Governed MCP transport failed'


def test_request_ids_advance():
    transport = Mock(side_effect=[reply(result={}), reply(2, result={})])
    adapter = OnaaDirectoryAdapter(enabled=True, transport=transport)
    adapter.call('get_vocabulary')
    adapter.call('get_vocabulary')
    assert [json.loads(call.args[1])['id'] for call in transport.call_args_list] == [1, 2]


@pytest.mark.parametrize('timeout', [0, -1, 61, float('inf'), float('nan'), True])
def test_invalid_timeout(timeout):
    with pytest.raises(ValueError):
        OnaaDirectoryAdapter(timeout=timeout)
