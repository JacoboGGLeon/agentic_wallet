"""Actual SDK routes and local persistence; no inference or AWS credentials required."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pydantic
import pytest
import agentic_systems as toolkit
import agentic_wallet as aw
from agentic_wallet._execution_index import locator_uri


class State(pydantic.BaseModel):
    x: int
    y: int = 0


def graph():
    @toolkit.tool
    def double(x: int) -> dict:
        """Double an integer."""
        return {'y': x * 2}
    definition = toolkit.Graph(State)
    definition.add_node('double', double)
    definition.add_edge(toolkit.START, 'double')
    definition.add_edge('double', toolkit.END)
    return definition


def owner(kind):
    if kind == 'agent': return toolkit.Agent('indexed_agent', graph=graph())
    if kind == 'system': return toolkit.System('indexed_system', graph=graph())
    if kind == 'environment':
        return toolkit.Environment('indexed_environment', graph=graph(), records=({'x': 7},))
    actor = toolkit.Agent('eval_target', graph=graph())
    return toolkit.Eval('indexed_eval', unit=actor, cases=({'input': {'x': 7}, 'expected': {'ok': True}},),
                        checks=(lambda result, case: {'ok': result.data['y'] == 14},))


@pytest.mark.parametrize('kind', ['agent', 'system', 'environment', 'eval'])
@pytest.mark.parametrize('route', ['run', 'arun', 'compiled.run', 'compiled.arun'])
def test_all_sixteen_standalone_routes(tmp_path, kind, route):
    actor = owner(kind)
    compiled = actor.compile()  # Created before capture too.
    target = compiled if route.startswith('compiled.') else actor
    method = route.rsplit('.', 1)[-1]
    args = ({'x': 7},) if kind in {'agent', 'system'} else ()
    with aw.capture(path=tmp_path/'wallet') as wallet:
        assert wallet.history().total == 0
        result = getattr(target, method)(*args)
        if method == 'arun': result = asyncio.run(result)
        assert result.ok and result.check_invariants().ok
        assert wallet.history().total == 1, 'Nested wrappers must not create extra roots.'
        saved = wallet.execution(result.execution_id)
        assert saved.evidence() == result.evidence()
        assert wallet.usage().execution_count == 1
    recovered = aw.open(path=tmp_path/'wallet')
    assert recovered.execution(result.execution_id).evidence() == result.evidence()


@pytest.mark.parametrize('asynchronous', [False, True])
def test_compiled_pause_resume_and_exact_terminal_snapshots(tmp_path, asynchronous):
    calls = []
    def approve(state: State):
        calls.append(state.x)
        return {'y': int(toolkit.pause({'question': 'approve'}))}
    definition = toolkit.Graph(State)
    definition.add_node('approve', approve)
    definition.add_edge(toolkit.START, 'approve'); definition.add_edge('approve', toolkit.END)
    compiled = toolkit.Agent('approval', graph=definition).compile()
    with aw.capture(path=tmp_path/'wallet') as wallet:
        paused = asyncio.run(compiled.arun({'x': 1})) if asynchronous else compiled.run({'x': 1})
        assert paused.status == 'paused'
        resumed = asyncio.run(compiled.aresume(paused, 9)) if asynchronous else compiled.resume(paused, 9)
        assert resumed.ok and resumed.data['y'] == 9 and calls == [1, 1]
        assert wallet.execution(paused.execution_id).evidence() == paused.evidence()
        assert wallet.execution(resumed.execution_id).evidence() == resumed.evidence()
        assert wallet.history().total == 2


def test_fresh_process_sixty_roots_read_work_is_linear(tmp_path):
    destination = tmp_path/'wallet'
    with aw.capture(path=destination) as wallet:
        compiled = owner('agent').compile()
        results = [compiled.run({'x': n}) for n in range(60)]
    ids = [r.execution_id for r in results]
    child = results[0].children[0].execution_id
    script = '''import json,sys
from unittest.mock import patch
import agentic_wallet as aw
reader=aw.open(path=sys.argv[1])
ids=json.loads(sys.argv[2])
with patch.object(reader._store,'read',wraps=reader._store.read) as reads, patch.object(reader._store,'list_records',wraps=reader._store.list_records) as lists:
    for key in ids: assert reader.execution(key).id==key
    direct_reads=reads.call_count
    direct_lists=lists.call_count
    assert reader.execution(sys.argv[3]).id==sys.argv[3]
    assert reader.history(limit=100).total==60
    assert reader.usage().execution_count==60
    print(json.dumps({'direct_reads':direct_reads,'direct_lists':direct_lists,'all_reads':reads.call_count,'all_lists':lists.call_count}))
'''
    process = subprocess.run([sys.executable, '-c', script, str(destination), json.dumps(ids), child],
                             capture_output=True, text=True, timeout=120)
    assert process.returncode == 0, process.stderr
    counts = json.loads(process.stdout.strip().splitlines()[-1])
    assert counts['direct_reads'] <= 120 and counts['direct_lists'] == 0
    assert counts['all_reads'] <= 180 and counts['all_lists'] <= 7, counts


def test_old_unindexed_records_need_one_scan_and_no_migration(tmp_path):
    destination = tmp_path/'wallet'
    with patch('agentic_wallet._execution_index.index_result'):
        with aw.capture(path=destination):
            actor = owner('agent')
            first, second = actor.run({'x': 1}), actor.run({'x': 2})
    before = {p.relative_to(destination): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in destination.rglob('*') if p.is_file()}
    reader = aw.open(path=destination)
    assert reader.execution(first.execution_id).output['y'] == 2
    with (patch.object(reader._store, 'read', side_effect=AssertionError('No repeated read')),
          patch.object(reader._store, 'list_records', side_effect=AssertionError('No repeated scan'))):
        assert reader.execution(second.execution_id).output['y'] == 4
    after = {p.relative_to(destination): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in destination.rglob('*') if p.is_file()}
    assert before == after


def test_index_write_failure_keeps_the_committed_result(tmp_path, caplog):
    with aw.capture(path=tmp_path/'wallet') as wallet:
        original = wallet._store.record
        def record(kind, *args, **kwargs):
            if kind == 'wallet.execution-index': raise OSError('optional index unavailable')
            return original(kind, *args, **kwargs)
        with patch.object(wallet._store, 'record', side_effect=record):
            result = owner('agent').run({'x': 3})
        assert result.ok and wallet.execution(result.execution_id).output['y'] == 6
    assert 'original evidence is retained' in caplog.text


def test_cached_results_still_validate_scope_and_ignore_foreign_locator(tmp_path):
    with aw.capture(path=tmp_path/'wallet') as wallet:
        result = owner('agent').run({'x': 4})
        wallet.execution(result.execution_id)
        identity = wallet._store.resolve_identity()
        with patch.object(wallet._store, 'resolve_identity', return_value=('other', *identity[1:])):
            with pytest.raises(aw.ScopeChangedError): wallet.execution(result.execution_id)
        from urllib.parse import urlsplit
        from urllib.request import url2pathname
        index_path = Path(url2pathname(urlsplit(locator_uri(wallet._store,result.execution_id)).path))
    document = json.loads(index_path.read_text())
    document['payload']['record_uri'] = (tmp_path/'outside.json').as_uri()
    index_path.write_text(json.dumps(document))
    reader = aw.open(path=tmp_path/'wallet')
    assert reader.execution(result.execution_id).output['y'] == 8
