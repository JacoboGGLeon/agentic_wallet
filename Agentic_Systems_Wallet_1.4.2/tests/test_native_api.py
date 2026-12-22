"""Actual SDK execution + simulated AWS; no language-model inference."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

work = Path(tempfile.mkdtemp(prefix="agentic-wallet-api-"))
metadata = work / "metadata.json"
metadata.write_text(json.dumps({"ResourceArn":"arn:aws:sagemaker:us-east-1:123456789012:app/d-demo/space-notebook/JupyterLab/default"}))
os.environ.update(AWS_ACCESS_KEY_ID="offline-test", AWS_SECRET_ACCESS_KEY="offline-test",
                  AWS_EC2_METADATA_DISABLED="true", AWS_DEFAULT_REGION="us-east-1",
                  REVIEW_AWS_DIR=str(work/"aws"), REVIEW_STUDIO_METADATA=str(metadata),
                  AGENTIC_WALLET_CONFIG=str(work/"config.json"))
import aws_stub
aws_stub.install()
import pydantic
import agentic_systems as toolkit
import agentic_wallet as aw
from agentic_wallet._storage import S3Store
from agentic_wallet._reports import metrics
from agentic_wallet.integrations import agentic_systems as integration


class State(pydantic.BaseModel):
    x: int
    y: int | None = None


@toolkit.tool
def twice(x: int) -> dict:
    """Double an integer deterministically."""
    return {"y": x*2}


skill = toolkit.skill(name="doubling", tools=(twice,))
graph = toolkit.Graph(State)
graph.add_node("twice", twice)
graph.add_edge(toolkit.START, "twice"); graph.add_edge("twice", toolkit.END)
agent = toolkit.Agent("native_test_agent", graph=graph, skills=(skill,))
sg = toolkit.Graph(State)
sg.add_node("agent", agent); sg.add_edge(toolkit.START, "agent"); sg.add_edge("agent", toolkit.END)
system = toolkit.System("native_test_system", graph=sg)


def environment():
    graph = toolkit.Graph(State)
    graph.add_node("system", system)
    graph.add_edge(toolkit.START, "system"); graph.add_edge("system", toolkit.END)
    return toolkit.Environment("native_test_environment", graph=graph, records=({"x":2},{"x":3}))


class NativeAPI(unittest.TestCase):
    def setUp(self):
        import agentic_wallet._api as api
        if api._PROCESS is not None:api._PROCESS.deactivate()
        self.prefix = f"s3://offline-wallet-tests/{self._testMethodName}/"
        aw.configure(s3=self.prefix)

    def test_activation_and_all_six_methods(self):
        wallet=aw.activate()
        self.assertIs(wallet,aw.activate())
        self.assertEqual(wallet.identity.person,"zz00001")
        self.assertEqual(wallet.identity.space,"space-notebook")
        self.assertEqual(integration.status()["methods"],14 if toolkit.__version__ == "2.2.0" else 12)
        sync=[agent.run({"x":4}),system.run({"x":4}),environment().run()]
        async def run():
            return [await agent.arun({"x":4}),await system.arun({"x":4}),await environment().arun()]
        results=sync+asyncio.run(run())
        self.assertTrue(all(r.ok and r.check_invariants().ok for r in results))
        self.assertEqual(len(wallet.history()),6)
        for result in results:
            saved=wallet.execution(result.execution_id)
            self.assertEqual(saved.output,result.data)
            self.assertTrue(saved.evidence()["children"])
        wallet.deactivate()
        agent.run({"x":4})
        self.assertEqual(wallet.history().total,6)
        self.assertEqual(wallet.usage().model_requests,0)
        self.assertIsNone(wallet.usage().total_tokens)

    def test_open_is_read_only_and_does_not_capture(self):
        wallet=aw.open()
        agent.run({"x":2})
        self.assertEqual(len(wallet.history()),0)
        with self.assertRaises(aw.ReadOnlyError):wallet.record(kind="demo.created",payload={})
        from agentic_wallet.budget import RequestBudget
        with self.assertRaises(aw.ReadOnlyError):RequestBudget(wallet,name="readonly",limit=1,spec={})
        with self.assertRaises(aw.NotFoundError):wallet.execution("missing")

    def test_scoped_capture_and_nested_contexts(self):
        agent.run({"x":1})
        with aw.capture() as wallet:
            first=system.run({"x":2})
            with aw.capture() as inner:
                second=agent.run({"x":3})
            third=agent.run({"x":4})
        agent.run({"x":5})
        self.assertEqual(wallet.history().total,3)
        self.assertEqual({r.id for r in wallet.history()}, {first.execution_id,second.execution_id,third.execution_id})
        self.assertEqual(inner.history().total,3)
        self.assertEqual(wallet.status().to_dict()["Captura"],"inactiva")

    def test_scoped_async_task_isolation(self):
        async def run():
            signal=asyncio.Event()
            async def outside():
                await signal.wait()
                return await agent.arun({"x":9})
            other=asyncio.create_task(outside())
            with aw.capture() as wallet:
                signal.set()
                inside=await agent.arun({"x":4})
                outside_result=await other
            return wallet,inside,outside_result
        wallet,inside,outside=asyncio.run(run())
        self.assertEqual([x.id for x in wallet.history()],[inside.execution_id])
        with self.assertRaises(aw.NotFoundError):wallet.execution(outside.execution_id)

    def test_late_async_task_does_not_reopen_closed_block(self):
        async def run():
            signal=asyncio.Event()
            async def late():
                await signal.wait()
                return await agent.arun({"x":7})
            with aw.capture() as wallet:
                task=asyncio.create_task(late())
            signal.set()
            result=await task
            return wallet,result
        wallet,result=asyncio.run(run())
        self.assertTrue(result.ok)
        self.assertEqual(wallet.history().total,0)

    def test_legacy_capture_conflict_is_explicit(self):
        from types import SimpleNamespace
        import sys
        if integration.status()["enabled"]:integration.disable()
        legacy=SimpleNamespace(status=lambda:{"enabled":True})
        with patch.dict(sys.modules,{"ada_wallet.integrations.agentic_systems":legacy}):
            with self.assertRaises(aw.CaptureError) as ctx:aw.activate()
            self.assertIn("restart",str(ctx.exception))
        self.assertFalse(integration.status()["enabled"])

    def test_inflight_capture_survives_deactivation(self):
        entered=threading.Event();release=threading.Event()
        def wait_node(state):
            entered.set()
            if not release.wait(10):raise RuntimeError("Test release timed out")
            return {"y":state.x*2}
        graph=toolkit.Graph(State);graph.add_node("wait",wait_node)
        graph.add_edge(toolkit.START,"wait");graph.add_edge("wait",toolkit.END)
        waiting=toolkit.Agent("inflight",graph=graph)
        wallet=aw.activate();box=[]
        thread=threading.Thread(target=lambda:box.append(waiting.run({"x":3})))
        thread.start();self.assertTrue(entered.wait(5))
        wallet.deactivate();release.set();thread.join(10)
        self.assertFalse(thread.is_alive());self.assertTrue(box[0].ok)
        self.assertEqual(wallet.execution(box[0].execution_id).output["y"],6)
        self.assertEqual(wallet.history().total,1)

    def test_reports_are_snapshots_and_rich(self):
        wallet=aw.activate();result=agent.run({"x":3})
        report=wallet.usage();history=wallet.history();detail=wallet.execution(result.execution_id)
        with patch.object(wallet._store,"list_records",side_effect=AssertionError("Unexpected S3 query")),patch.object(wallet._store,"read",side_effect=AssertionError("Unexpected S3 query")):
            for value in (report,history,detail):
                value.to_dict();value.to_json()
                from html import unescape
                html=unescape(value._repr_html_())
                expected="Consumo" if value is report else "Histórico" if value is history else "native_test_agent"
                self.assertIn(expected,html)
                value.show()
            detail.show(view="activity");detail.show(view="evidence")
        self.assertIsNone(metrics({"usage":{"requests":7}})["model_requests"])
        self.assertEqual(metrics({"usage":{"inference_requests":0}})["model_requests"],0)

    def test_history_filters_pagination_and_legacy(self):
        wallet=aw.activate();first=agent.run({"x":2});second=system.run({"x":3})
        # Previous version's manual result shape and duplicate automatic record.
        old={"execution_id":"legacy-root","status":"completed","data":{"old":True},"children":[],
             "meta":{"name":"legacy-owner","kind":"system"},"usage":{"input_tokens":7,"output_tokens":3,"total_tokens":10,"inference_requests":1}}
        wallet._store.record("agentic.result",{"system_name":"legacy-owner","evidence":old})
        wallet._store.record("agentic.result",{"owner_name":"legacy-owner","owner_kind":"system","evidence":old,"status":"completed"})
        # A child saved manually must not be counted again when its parent also exists.
        child=first.evidence()["children"][0]
        wallet._store.record("agentic.result",{"system_name":"child-copy","evidence":child})
        wallet._store.record("agentic.started",{"call_id":"unfinished-call","owner_name":"interrupted","started_at":"2026-12-01T00:00:00+00:00"})
        history=wallet.history(limit=2)
        self.assertEqual(history.total,4);self.assertEqual(len(history),2);self.assertTrue(history.has_more)
        self.assertEqual(len(history.next_page()),2);self.assertFalse(history.next_page().has_more)
        self.assertEqual(len(wallet.history(status="incomplete")),1)
        self.assertEqual(wallet.execution("legacy-root").output,{"old":True})
        self.assertEqual(wallet.usage().total_tokens,10)
        self.assertEqual(wallet.usage().missing_tokens,3)
        self.assertEqual(len(wallet.history(name="native_test_agent")),1)
        self.assertEqual(wallet.usage(run_ids=[first.execution_id,second.execution_id]).execution_count,2)
        self.assertEqual(wallet.usage(run_ids=[]).execution_count,0)
        with self.assertRaises(aw.NotFoundError):wallet.usage(run_id="missing")
        with self.assertRaises(ValueError):wallet.usage(run_id="x",run_ids=["x"])
        with self.assertRaises(ValueError):wallet.history(since="2026-12-10",until="2026-12-01")
        self.assertEqual(len(wallet.history(since="2000-01-01",until="2100-01-01")),4)

    def test_write_failures_preserve_business_semantics(self):
        wallet=aw.activate()
        with patch.object(wallet._store,"record",side_effect=OSError("S3 unavailable")):
            with self.assertRaises(aw.RecordingError) as ctx:agent.run({"x":2})
            self.assertEqual(ctx.exception.stage,"start")
        record=wallet._store.record
        def fail_finish(kind,*args,**kwargs):
            if kind=="agentic.result":raise OSError("Final write unavailable")
            return record(kind,*args,**kwargs)
        with patch.object(wallet._store,"record",side_effect=fail_finish):
            with self.assertRaises(aw.RecordingError) as ctx:agent.run({"x":3})
            self.assertEqual(ctx.exception.stage,"finish")
            self.assertEqual(ctx.exception.result.data["y"],6)
        self.assertEqual(wallet.history()[0].status,"incomplete")

    def test_scope_change_and_cross_person_reads_rejected(self):
        wallet=aw.activate()
        original=metadata.read_text()
        try:
            metadata.write_text(original.replace("space-notebook","other-space"))
            with self.assertRaises(aw.ScopeChangedError):agent.run({"x":1})
            with self.assertRaises(aw.ScopeChangedError):wallet.history()
        finally:metadata.write_text(original)
        self.assertEqual(wallet.history().total,0)
        with self.assertRaises(ValueError):wallet._store.read(self.prefix+"another-person/records/x.json")

    def test_exact_old_wallet_record_bytes_are_readable(self):
        wallet=aw.open()
        raw=(Path(__file__).parent/"fixtures/legacy_ada_wallet_record.json").read_bytes()
        old=json.loads(raw);payload=old["payload"];ev=payload["evidence"]
        key=wallet._store._prefix+"records/agentic.result/legacy-fixture/"+old["record_id"]+".json"
        wallet._store._s3.put_object(Bucket=wallet._store._bucket,Key=key,Body=raw,IfNoneMatch="*")
        recovered=wallet.execution(ev["execution_id"])
        self.assertEqual(recovered.output,ev["data"])
        self.assertEqual(recovered.evidence(),ev)
        self.assertEqual(wallet.history().total,1)
        self.assertEqual(wallet.usage().total_tokens,ev["usage"]["total_tokens"])

    def test_activity_is_a_read_only_projection(self):
        wallet=aw.activate();result=system.run({"x":3})
        detail=wallet.execution(result.execution_id)
        with patch.object(wallet._store,"read",side_effect=AssertionError("Unexpected read")):
            activity=detail.activity()
        self.assertEqual(len(activity["tools"]),1)
        self.assertEqual(activity["tools"][0]["output"],{"y":6})
        self.assertTrue(activity["tools"][0]["ok"])
        self.assertEqual(activity["tools"][0]["owner"],"native_test_agent")
        self.assertEqual({p["kind"] for p in activity["participants"]},{"system","agent"})
        self.assertEqual(activity["messages"],[])
        self.assertTrue(activity["skills"])

    def test_monitor_url_validation(self):
        from agentic_wallet.monitor import proxy_url
        self.assertEqual(proxy_url(8767,"/jupyterlab/default/"),"/jupyterlab/default/proxy/8767/")
        self.assertEqual(proxy_url(8768,"/user/person/"),"/user/person/proxy/8768/")
        self.assertEqual(proxy_url(8767,"https://studio.example/jupyterlab/default/"),"https://studio.example/jupyterlab/default/proxy/8767/")
        for value in ("//evil.example/","/a/../b/","https://example/?token=secret","relative/path"):
            with self.assertRaises(ValueError):proxy_url(8767,value)
        wallet=aw.open()
        for value in (0,True,1023,65536):
            with self.assertRaises(ValueError):wallet.monitor(port=value)

    def test_manual_records_and_configuration_conflict(self):
        wallet=aw.activate();receipt=wallet.record(kind="document.generated",payload={"id":"DOC-1"})
        self.assertEqual(receipt.status,"stored")
        self.assertEqual(wallet._store.read(receipt.uri).payload,{"id":"DOC-1"})
        with self.assertRaises(aw.ConfigurationError):aw.activate(s3="s3://offline-wallet-tests/different/")
        self.assertEqual(aw.open().history().total,0)


if __name__=="__main__":unittest.main(verbosity=2)
