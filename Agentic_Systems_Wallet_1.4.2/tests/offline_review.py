"""Run the delivered notebook in fresh kernels using the installed wheel and fake AWS HTTP."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from importlib.metadata import version, distribution
import nbformat
from nbclient import NotebookClient

ROOT=Path(__file__).resolve().parents[1]
VALIDATION=Path(os.environ.get("REVIEW_VALIDATION_DIR", ROOT/"validation"))
VALIDATION.mkdir(exist_ok=True)
work=Path(tempfile.mkdtemp(prefix="agentic-wallet-notebook-"))
metadata=work/"metadata.json"
metadata.write_text(json.dumps({"ResourceArn":"arn:aws:sagemaker:us-east-1:123456789012:app/d-demo/space-notebook/JupyterLab/default"}))
os.environ.update(AWS_ACCESS_KEY_ID="offline-test",AWS_SECRET_ACCESS_KEY="offline-test",
                  AWS_EC2_METADATA_DISABLED="true",AWS_DEFAULT_REGION="us-east-1",
                  REVIEW_AWS_DIR=str(work/"aws"),REVIEW_STUDIO_METADATA=str(metadata),
                  AGENTIC_WALLET_CONFIG=str(work/"config.json"),PIP_NO_INDEX="1")
source=ROOT/"Recepciones_Cuatro_Soluciones_Agentic_Wallet.ipynb"
wheel=ROOT/"dist/agentic_wallet-1.2.1-py3-none-any.whl"
# Test bytes from the installed wheel, not PYTHONPATH source.
with zipfile.ZipFile(wheel) as archive:
    for entry in archive.namelist():
        if entry.startswith("agentic_wallet/") and not entry.endswith("/"):
            assert archive.read(entry)==Path(distribution("agentic-wallet").locate_file(entry)).read_bytes(),entry
sdk_wheel=os.environ.get("AGENTIC_REVIEW_SDK_WHEEL")
sdk_hash=None
if sdk_wheel:
    with zipfile.ZipFile(sdk_wheel) as archive:
        for entry in archive.namelist():
            if entry.startswith("agentic_systems/") and not entry.endswith("/"):
                assert archive.read(entry)==Path(distribution("agentic-systems").locate_file(entry)).read_bytes(),entry
    sdk_hash=hashlib.sha256(Path(sdk_wheel).read_bytes()).hexdigest()
reports=[]
for mode in (True,False):
    nb=nbformat.read(source,as_version=4)
    prelude="import sys; sys.path.insert(0, "+repr(str(ROOT/"tests"))+"); import aws_stub; aws_stub.install()"
    nb.cells.insert(0,nbformat.v4.new_code_cell(prelude))
    for cell in nb.cells:
        if cell.cell_type=="code":
            cell.source=cell.source.replace("EJECUTAR_NUEVAS = False",f"EJECUTAR_NUEVAS = {mode}")
            if "monitor = wallet.monitor()" in cell.source:
                cell.source="import socket\nwith socket.socket() as probe:\n    probe.bind(('127.0.0.1',0))\n    test_port=probe.getsockname()[1]\nmonitor = wallet.monitor(port=test_port)\nmonitor"
    nb.cells.append(nbformat.v4.new_code_cell(r'''
assert wallet.identity.person == "zz00001"
assert wallet.identity.space == "space-notebook"
assert historial.total == 4 and memoria.history().total == 4
assert informe.total_tokens == 360
assert informe.model_requests == 8
assert informe.sdk_requests == 18
assert datos_consumo["coverage"] == {"missing_tokens":0,"missing_model_requests":0}
assert ejecucion.kind == "environment"
evidencia=ejecucion.evidence()
assert [d["diferencia"] for d in evidencia["data"]["outputs"]] == [-2,0,1]
assert [d["pedido_id"] for d in evidencia["data"]["outputs"]] == ["R-001","R-002","R-003"]
assert evidencia["data"]["summary"]["state"] == {"procesadas":3,"valor_recibido_centavos":88000}
assert len(herramientas(evidencia)) == 6
all_tools=[]; model_actors=[]
for summary in wallet.history():
    detail=wallet.execution(summary.id)
    ev=detail.evidence()
    all_tools.extend(herramientas(ev))
    model_actors.extend(n for n in recorrer(ev) if n.get("meta",{}).get("kind")=="model")
    entradas=lote if summary.kind=="environment" else [pedido]
    salidas=detail.output["outputs"] if summary.kind=="environment" else [detail.output]
    assert len(entradas)==len(salidas)
    for salida,entrada in zip(salidas,entradas):comprobar_solucion(salida,entrada)
assert len(all_tools)==12 and all(t["ok"] for t in all_tools)
assert len(model_actors)==6
assert all(n["meta"]["framework"]=="native" and n["engine"]=="bedrock-runtime" and n["model"]==MODEL_ID for n in model_actors)
if EJECUTAR_NUEVAS:
    assert consumo_recorrido.execution_count==4
    assert consumo_recorrido.total_tokens==360
    assert len(consumo_recorrido.groups)==4
else:
    assert not resultados
assert len(list(wallet._store.list_records("agentic.started")))==4
assert len(list(wallet._store.list_records("agentic.result")))==4
attempts=[wallet._store.read(u).payload for u in wallet._store.list_records("wallet.attempt")]
assert sum(p["name"]=="recepciones-cuatro-soluciones-v1" for p in attempts)==8
from agentic_wallet.budget import BudgetExceeded
if EJECUTAR_NUEVAS:
    cap=RequestBudget(wallet,name="offline-negative-cap",limit=1,spec={"test":True})
    cap.reserve()
    assert cap.used()==1
    try:
        cap.reserve()
        raise AssertionError("Persistent cap did not stop")
    except BudgetExceeded:pass
else:
    negative=[wallet._store.read(u).payload for u in wallet._store.list_records("wallet.attempt")]
    assert sum(x["name"]=="offline-negative-cap" for x in negative)==1
try:
    wallet._store.read(S3_URI+"another-person/records/x.json")
    raise AssertionError("Cross-person read accepted")
except ValueError:pass
assert "ada_wallet" not in sys.modules
assert monitor.running and "/proxy/" in monitor.url
assert "Abrir monitor" in monitor._repr_html_()
monitor.stop()
assert not monitor.running
aviso("VALIDACIÓN SIMULADA", "Cuatro soluciones, recuperación y lanzador del monitor: correctos.")
'''))
    name="simulated-execution" if mode else "history-only"
    try:
        executed=NotebookClient(nb,timeout=300,kernel_name="python3",resources={"metadata":{"path":str(ROOT)}}).execute()
    except Exception:
        nbformat.write(nb,VALIDATION/(name+"-failed-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+".ipynb"))
        raise
    nbformat.write(executed,VALIDATION/(name+".ipynb"))
    from html import unescape
    htmls=[unescape(o["data"]["text/html"]) for c in executed.cells for o in c.get("outputs",[]) if "text/html" in o.get("data",{})]
    assert any("Histórico" in h for h in htmls)
    assert any("Consumo" in h and "Peticiones modelo" in h for h in htmls)
    assert any("Tools ejecutadas" in h for h in htmls)
    reports.append({"mode":name,"passed":True,"rich_html_outputs":len(htmls)})
calls=[json.loads(line) for line in (work/"aws/calls.jsonl").read_text().splitlines()]
assert sum(c["service"]=="bedrock-runtime" for c in calls)==8
receipt={"validated_at":datetime.now(timezone.utc).isoformat(),"mode":"real installed SDK and wallet wheels; AWS HTTP simulated; no live inference",
         "python":sys.version,"wallet_version":version("agentic-wallet"),"sdk_version":version("agentic-systems"),
         "sdk_wheel_sha256":sdk_hash,"wallet_wheel_sha256":hashlib.sha256(wheel.read_bytes()).hexdigest(),
         "notebook_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),"rich_version":version("rich"),
         "tests":reports,"root_executions":4,"batch_records":3,"successful_tool_events":12,
         "simulated_model_requests":8,"simulated_sdk_requests":18,"simulated_tokens":360,
         "native_model_actors":6,"history_second_kernel_added_model_requests":0,
         "monitor_launcher_started_and_stopped_in_both_kernels":True,"live_ada_iam_s3_bedrock_proxy":"not tested","test_aws_directory":str(work/"aws"),"test_metadata":str(metadata),"test_config":str(work/"config.json")}
(VALIDATION/"receipt.json").write_text(json.dumps(receipt,indent=2))
(VALIDATION/"test-context.json").write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt,indent=2))
