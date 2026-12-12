"""File: tests/test_opik_adapter.py. All external I/O is replaced by fakes."""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import json

import pytest

from integrations.opik.adapter import ExportError, OpikAdapter


TRACE_ID = '01912345-6789-7abc-8def-0123456789ab'
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def trace(adapter, **overrides):
    args = dict(
        trace_id=TRACE_ID,
        name='approved-summary',
        start_time=START,
        end_time=START + timedelta(seconds=1),
    )
    args.update(overrides)
    return adapter.record_trace(**args)


def client(**kwargs):
    return OpikAdapter('https://opik.example/api', 'evaluation', 'team', **kwargs)


def unexpected(*args):
    pytest.fail('unexpected callback or I/O')


def test_default_disabled_even_with_callbacks():
    with pytest.raises(PermissionError, match='disabled'):
        trace(client(transport=unexpected, approve=unexpected))


@pytest.mark.parametrize('kwargs', [dict(), dict(transport=unexpected), dict(approve=unexpected)])
def test_missing_dependencies_fail_closed(kwargs):
    with pytest.raises(PermissionError):
        trace(client(enabled=True, **kwargs))


@pytest.mark.parametrize('decision', [False, None, 1, 'approved'])
def test_denial_does_not_call_transport(decision):
    with pytest.raises(PermissionError):
        trace(client(enabled=True, approve=lambda request: decision, transport=unexpected))


def test_exact_request_approved_before_transport():
    approved = []
    sent = []

    def approve(request):
        with pytest.raises(FrozenInstanceError):
            request.url = 'https://other.example'
        approved.append(request)
        return True

    def transport(request, timeout):
        assert approved == [request]
        assert request is approved[0]
        sent.append(request)
        assert timeout == 10.0
        return 204

    adapter = client(enabled=True, approve=approve, transport=transport)
    assert trace(adapter) == TRACE_ID
    assert len(sent) == 1
    request = sent[0]
    assert request.method == 'POST'
    assert request.url == 'https://opik.example/api/v1/private/traces'
    assert dict(request.headers) == {
        'Content-Type': 'application/json', 'Comet-Workspace': 'team'
    }
    assert json.loads(request.body) == {
        'id': TRACE_ID,
        'project_name': 'evaluation',
        'name': 'approved-summary',
        'start_time': '2026-01-01T00:00:00Z',
        'end_time': '2026-01-01T00:00:01Z',
    }


@pytest.mark.parametrize('changes', [
    {'trace_id': 'not-a-uuid'},
    {'trace_id': '550e8400-e29b-41d4-a716-446655440000'},
    {'name': 'bad\nname'},
    {'name': 'x' * 257},
    {'start_time': datetime(2026, 1, 1)},
    {'end_time': START - timedelta(seconds=1)},
])
def test_invalid_summary_never_reaches_callbacks(changes):
    adapter = client(enabled=True, approve=unexpected, transport=unexpected)
    with pytest.raises(ValueError):
        trace(adapter, **changes)


@pytest.mark.parametrize('url', [
    'http://opik.example/api',
    'https://user:password@opik.example/api',
    'https://opik.example/api?token=value',
    'https://opik.example/api#fragment',
    'https://opik.example:bad/api',
    'https://opik.example/\napi',
])
def test_unsafe_configuration_rejected(url):
    with pytest.raises(ValueError):
        OpikAdapter(url, 'project', 'workspace')


@pytest.mark.parametrize('timeout', [0, -1, 61, float('inf'), float('nan')])
def test_timeout_bounded(timeout):
    with pytest.raises(ValueError):
        client(timeout=timeout)


@pytest.mark.parametrize('status', [301, 400, 409, 500, None, True])
def test_unsuccessful_response_not_retried(status):
    calls = []

    def transport(request, timeout):
        calls.append(request)
        return status

    with pytest.raises(ExportError):
        trace(client(enabled=True, approve=lambda request: True, transport=transport))
    assert len(calls) == 1


def test_transport_failure_is_sanitized_and_not_retried():
    calls = []

    def transport(request, timeout):
        calls.append(request)
        raise OSError('sensitive upstream error')

    with pytest.raises(ExportError, match='outcome is unknown') as caught:
        trace(client(enabled=True, approve=lambda request: True, transport=transport))
    assert 'sensitive' not in str(caught.value)
    assert len(calls) == 1
