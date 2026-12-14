"""Pytest integration entry points; isolate global AWS/UI instrumentation."""
import json
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[2]
TESTS = Path(__file__).resolve().parent


def run(command, env, log, timeout=420):
    __tracebackhide__ = True  # Report child diagnostics, not the inherited environment.
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=timeout)
    log.write_text(result.stdout + '\n' + result.stderr, encoding='utf-8')
    assert result.returncode == 0, log.read_text(encoding='utf-8')[-16000:]


@pytest.fixture(scope='session')
def walkthrough(tmp_path_factory):
    work = tmp_path_factory.mktemp('walkthrough')
    env = dict(os.environ, REVIEW_WORK_DIR=str(work), PYTHONUTF8='1')
    bootstrap = work / 'coverage-bootstrap'
    bootstrap.mkdir()
    (bootstrap / 'sitecustomize.py').write_text('import coverage; coverage.process_startup()\n', encoding='utf-8')
    coverage_dir = ROOT / 'test-results/subprocess-coverage'
    coverage_dir.mkdir(parents=True, exist_ok=True)
    env.update(COVERAGE_PROCESS_START=str(ROOT / 'coverage.ini'),
               AGENTIC_WALLET_SOURCE=str(Path(importlib.util.find_spec('agentic_wallet').origin).parent),
               COVERAGE_FILE=str(coverage_dir / '.coverage'),
               PYTHONPATH=os.pathsep.join([str(bootstrap), env.get('PYTHONPATH', '')]))
    run([sys.executable, str(TESTS / 'validate_notebook.py')], env, work / 'notebook.log')
    receipt = json.loads((work / 'test-context.json').read_text(encoding='utf-8'))
    return work, env, receipt


@pytest.mark.integration
def test_notebook_roundtrip_in_two_isolated_kernels(walkthrough):
    _, _, receipt = walkthrough
    assert [test['simulated_model_requests'] for test in receipt['tests']] == [8, 0]
    assert receipt['tests'][1]['s3_writes'] == 0
    assert all(test['passed'] and test['monitor_start_stop'] for test in receipt['tests'])


@pytest.mark.integration
def test_dashboard_six_cases(walkthrough):
    work, env, _ = walkthrough
    env = dict(env, REVIEW_VALIDATION_DIR=str(work))
    run([sys.executable, '-m', 'pytest', '--noconftest', str(TESTS / 'test_dashboard.py'), '-q'],
        env, work / 'dashboard.log')
    assert '6 passed' in (work / 'dashboard.log').read_text(encoding='utf-8')


@pytest.mark.integration
@pytest.mark.browser
def test_real_browser_http_and_websocket_proxy(walkthrough):
    work, env, _ = walkthrough
    env = dict(env, REVIEW_VALIDATION_DIR=str(work))
    run([sys.executable, str(TESTS / 'test_proxy_browser.py')], env, work / 'browser.log')
    receipt = json.loads((work / 'browser-receipt.json').read_text(encoding='utf-8'))
    assert receipt['passed'] and receipt['real_streamlit_server']
    assert receipt['proxy_websocket_connections'] >= 1
    assert receipt['dashboard_added_model_requests'] == receipt['dashboard_added_s3_writes'] == 0
