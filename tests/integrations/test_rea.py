"""Offline tests for integrations/rea/adapter.py.

Suggested new file: tests/test_rea_adapter.py
Tool names here are fixtures, not claims about REA's published catalog.
"""

import pytest

from integrations.rea.adapter import REAAdapter, REAError


TOOL = 'reviewed_fixture_tool'


def make_adapter(exchange, **overrides):
    options = dict(
        allowed_tools=frozenset({TOOL}),
        exchange=exchange,
        authorize=lambda name, args: True,
        enabled=True,
    )
    options.update(overrides)
    return REAAdapter(**options)


def success(request):
    return {
        'jsonrpc': '2.0', 'id': request['id'],
        'result': {'content': [{'type': 'text', 'text': 'fixture evidence'}]},
    }


def test_disabled_by_default():
    calls = []
    adapter = REAAdapter(
        allowed_tools=frozenset({TOOL}), exchange=calls.append,
        authorize=lambda *_: True,
    )
    with pytest.raises(PermissionError):
        adapter.call_tool(TOOL, {})
    assert calls == []


def test_authorized_request_and_untrusted_result():
    requests = []
    decisions = []

    def exchange(request):
        requests.append(request)
        return success(request)

    def authorize(name, arguments):
        decisions.append((name, arguments))
        return True

    adapter = make_adapter(exchange, authorize=authorize)
    arguments = {'target': '/approved/fixture'}
    first = adapter.call_tool(TOOL, arguments)
    adapter.call_tool(TOOL, arguments)
    assert requests[0] == {
        'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {'name': TOOL, 'arguments': arguments},
    }
    assert requests[1]['id'] == 2
    assert len(decisions) == 2
    assert first['untrusted'] is True
    assert first['result']['content'][0]['text'] == 'fixture evidence'


@pytest.mark.parametrize('overrides,name', [
    ({}, 'not_allowlisted'),
    ({'authorize': lambda *_: False}, TOOL),
    ({'authorize': lambda *_: 1}, TOOL),
    ({'authorize': None}, TOOL),
    ({'exchange': None}, TOOL),
])
def test_fail_closed_without_io(overrides, name):
    def forbidden(request):
        pytest.fail('transport must not run')

    adapter = make_adapter(forbidden, **overrides)
    with pytest.raises(PermissionError):
        adapter.call_tool(name, {})


def test_authorizer_cannot_mutate_request():
    def authorize(name, args):
        args['nested']['value'] = 'changed'
        return True

    def exchange(request):
        assert request['params']['arguments']['nested']['value'] == 'original'
        return success(request)

    args = {'nested': {'value': 'original'}}
    make_adapter(exchange, authorize=authorize).call_tool(TOOL, args)
    assert args['nested']['value'] == 'original'


@pytest.mark.parametrize('response', [
    {},
    {'jsonrpc': '2.0', 'id': 99, 'result': {'content': []}},
    {'jsonrpc': '2.0', 'id': True, 'result': {'content': []}},
    {'jsonrpc': '2.0', 'id': 1, 'error': {'message': 'private detail'}},
    {'jsonrpc': '2.0', 'id': 1, 'result': {'content': []}, 'error': {}},
    {'jsonrpc': '2.0', 'id': 1, 'result': {'isError': True, 'content': []}},
    {'jsonrpc': '2.0', 'id': 1, 'result': {'isError': 'false', 'content': []}},
    {'jsonrpc': '2.0', 'id': 1, 'result': {'content': 'bad'}},
])
def test_rejects_bad_or_failed_responses(response):
    with pytest.raises(REAError):
        make_adapter(lambda request: response).call_tool(TOOL, {})


def test_transport_errors_are_redacted_and_not_retried():
    calls = []

    def exchange(request):
        calls.append(request)
        raise OSError('private upstream detail')

    with pytest.raises(REAError) as error:
        make_adapter(exchange).call_tool(TOOL, {})
    assert str(error.value) == 'REA exchange failed'
    assert len(calls) == 1


def test_non_json_arguments_fail_before_io():
    calls = []
    with pytest.raises((TypeError, ValueError)):
        make_adapter(calls.append).call_tool(TOOL, {'bad': object()})
    assert calls == []
