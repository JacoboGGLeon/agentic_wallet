import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from importlib.metadata import distribution, version
import zipfile
import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / 'examples'
WALLET_VERSION = version('agentic-wallet')
work = Path(os.environ['REVIEW_WORK_DIR'])
work.mkdir(parents=True, exist_ok=True)
for name in ('ipython', 'jupyter', 'runtime'):
    (work / name).mkdir()
(work / 'isolated').mkdir()
metadata = work / 'metadata.json'
metadata.write_text(json.dumps({'ResourceArn': 'arn:aws:sagemaker:us-east-1:123456789012:app/d-demo/space-notebook/JupyterLab/default'}))
os.environ.update(
    AWS_ACCESS_KEY_ID='offline-test', AWS_SECRET_ACCESS_KEY='offline-test',
    AWS_EC2_METADATA_DISABLED='true', AWS_DEFAULT_REGION='us-east-1',
    REVIEW_AWS_DIR=str(work / 'aws'), REVIEW_STUDIO_METADATA=str(metadata),
    AGENTIC_WALLET_CONFIG=str(work / 'config.json'),
    AGENTIC_WALLET_S3='s3://offline-wallet-tests/ada-bundle/',
    IPYTHONDIR=str(work / 'ipython'), JUPYTER_CONFIG_DIR=str(work / 'jupyter'),
    JUPYTER_RUNTIME_DIR=str(work / 'runtime'), PYTHONUTF8='1', PIP_NO_INDEX='1',
)
wheel = Path(os.environ.get('AGENTIC_REVIEW_WALLET_WHEEL', ROOT / f'release-dist/agentic_wallet-{WALLET_VERSION}-py3-none-any.whl'))
with zipfile.ZipFile(wheel) as archive:
    for entry in archive.namelist():
        if entry.startswith('agentic_wallet/') and not entry.endswith('/'):
            assert archive.read(entry) == Path(distribution('agentic-wallet').locate_file(entry)).read_bytes(), entry
assert version('agentic-wallet') == WALLET_VERSION
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

def calls():
    file = work / 'aws/calls.jsonl'
    return [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []

tests = []
for generate in (True, False):
    before = calls()
    nb = nbformat.read(BUNDLE / 'Recepciones_Cuatro_Soluciones_Agentic_Wallet.ipynb', as_version=4)
    prelude = ('import sys; sys.path.insert(0, ' + repr(str(ROOT / 'Agentic_Systems_Wallet_1.4.2/tests')) + '); '
               'import aws_stub; aws_stub.install()\nfrom importlib.metadata import version\n'
               f'assert version("agentic-wallet") == {WALLET_VERSION!r}\n'
               'from importlib.abc import MetaPathFinder\n'
               'class RejectLocalSupport(MetaPathFinder):\n'
               '    def find_spec(self, fullname, path=None, target=None):\n'
               '        if fullname == "notebook_support" or fullname.startswith("notebook_support."):\n'
               '            raise ModuleNotFoundError("Local notebook support forbidden by validation")\n'
               'sys.meta_path.insert(0, RejectLocalSupport())')
    nb.cells.insert(0, nbformat.v4.new_code_cell(prelude))
    for cell in nb.cells:
        if cell.cell_type != 'code':
            continue
        if cell.source.startswith('%pip install'):
            cell.source = f'assert version("agentic-wallet") == {WALLET_VERSION!r} # wheel verified outside kernel'
        cell.source = cell.source.replace('EJECUTAR_NUEVAS = False', f'EJECUTAR_NUEVAS = {generate}')
        if 'monitor = wallet.monitor()' in cell.source:
            cell.source = ('import socket\nwith socket.socket() as probe:\n'
                           '    probe.bind(("127.0.0.1", 0))\n    test_port = probe.getsockname()[1]\n'
                           'monitor = wallet.monitor(port=test_port)\nmonitor')
    nb.cells.append(nbformat.v4.new_code_cell('''
assert wallet.identity.person == 'zz00001'
assert wallet.identity.space == 'space-notebook'
assert historial.total == memoria.history().total == 4
assert informe.total_tokens == 360 and informe.model_requests == 8
assert ejecucion.kind == 'environment'
evidence = ejecucion.evidence()
assert [row['diferencia'] for row in evidence['data']['outputs']] == [-2, 0, 1]
assert evidence['data']['summary']['state'] == {'procesadas': 3, 'valor_recibido_centavos': 88000}
assert sum(len(herramientas(wallet.execution(item.id).evidence())) for item in wallet.history()) == 12
if EJECUTAR_NUEVAS:
    assert len(resultados) == 4
else:
    assert not resultados
assert monitor.running and '/proxy/' in monitor.url
monitor.stop()
assert not monitor.running
'''))
    mode = 'simulated-execution' if generate else 'history-only'
    try:
        executed = NotebookClient(nb, timeout=300, kernel_name='python3',
                      resources={'metadata': {'path': str(work / 'isolated')}}).execute()
    except BaseException:
        nbformat.write(nb, work / (mode + '-failed.ipynb'))
        raise
    nbformat.write(executed, work / (mode + '.ipynb'))
    new = calls()[len(before):]
    models = sum(row['service'] == 'bedrock-runtime' for row in new)
    writes = sum(row['operation'] == 'PutObject' for row in new)
    assert models == (8 if generate else 0)
    if not generate:
        assert writes == 0
    tests.append({'mode': mode, 'passed': True, 'simulated_model_requests': models,
                  's3_writes': writes, 'monitor_start_stop': True})
receipt = {
    'wallet_version': WALLET_VERSION, 'sdk_version': version('agentic-systems'),
    'scope': 'Installed wheel and real SDK; AWS HTTP simulated; no live inference',
    'wheel_sha256': hashlib.sha256(wheel.read_bytes()).hexdigest(),
    'notebook_sha256': hashlib.sha256((BUNDLE / 'Recepciones_Cuatro_Soluciones_Agentic_Wallet.ipynb').read_bytes()).hexdigest(),
    'tests': tests, 'execution_directory': 'isolated directory without support files',
    'notebook_support_imports': 'explicitly blocked during both kernel runs',
    'live_ada_iam_s3_bedrock_proxy': 'not tested',
}
receipt.update(test_aws_directory=str(work / 'aws'), test_metadata=str(metadata),
               test_config=str(work / 'config.json'))
(work / 'test-context.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt, indent=2))
