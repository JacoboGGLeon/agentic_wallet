"""Streamlit AppTest against actual library queries and the walkthrough's simulated S3."""
from pathlib import Path
import importlib.util
import json
import os
import unittest

ROOT=Path(__file__).resolve().parents[1]
receipt=json.loads((Path(os.environ.get("REVIEW_VALIDATION_DIR", ROOT/"validation"))/"test-context.json").read_text())
os.environ.update(AWS_ACCESS_KEY_ID="offline-test",AWS_SECRET_ACCESS_KEY="offline-test",
                  AWS_EC2_METADATA_DISABLED="true",AWS_DEFAULT_REGION="us-east-1",
                  REVIEW_AWS_DIR=receipt["test_aws_directory"],REVIEW_STUDIO_METADATA=receipt["test_metadata"],
                  AGENTIC_WALLET_CONFIG=receipt["test_config"],STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
import aws_stub
aws_stub.install()
import agentic_wallet
from streamlit.testing.v1 import AppTest
APP=Path(importlib.util.find_spec("agentic_wallet").submodule_search_locations[0])/"_monitor_app.py"


def calls():
    return [json.loads(line) for line in (Path(os.environ['REVIEW_AWS_DIR'])/'calls.jsonl').read_text().splitlines()]


class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from agentic_wallet._storage import S3Store
        fixture=S3Store("s3://offline-dashboard-tests/failed-case/")
        fixture.record("agentic.result",{"owner_name":"failed_fixture","owner_kind":"agent","status":"failed",
                       "evidence":{"execution_id":"failed-fixture-run","status":"failed","ok":False,
                                   "data":None,"usage":{},"children":[],"meta":{"name":"failed_fixture","kind":"agent"},
                                   "errors":[{"code":"test_failure","message":"Fallo de prueba conservado"}]}})
        cls.before_models=sum(c['service']=='bedrock-runtime' for c in calls())
        cls.before_writes=sum(c['operation']=='PutObject' for c in calls())
        cls.wallet=agentic_wallet.open()

    @classmethod
    def tearDownClass(cls):
        assert sum(c['service']=='bedrock-runtime' for c in calls())==cls.before_models
        assert sum(c['operation']=='PutObject' for c in calls())==cls.before_writes

    def app(self):
        app=AppTest.from_file(str(APP),default_timeout=60).run()
        self.assertFalse(app.exception,app.exception)
        return app

    def test_overview_matches_wallet_and_has_no_chat(self):
        app=self.app();usage=self.wallet.usage()
        self.assertEqual([m.value for m in app.metric[:4]],["4",str(usage.total_tokens),str(usage.model_requests),"0"])
        self.assertEqual(len(app.chat_input),0)
        self.assertEqual(len(app.chat_message),0)
        self.assertIn("Mi wallet",[t.value for t in app.title])
        self.assertGreater(len(app.dataframe),5)
        app.button(key="refresh").click().run()
        self.assertFalse(app.exception)

    def test_execution_selection_and_filters(self):
        app=self.app()
        agent=next(i for i in self.wallet.history() if i.name=="recepcion_model_based")
        app.selectbox(key="execution_id").set_value(agent.id).run()
        self.assertFalse(app.exception)
        surface = [m.value for m in app.markdown] + [str(d.value) for d in app.dataframe]
        self.assertTrue(any("[SIMULADO]" in value for value in surface))
        app.text_input(key="name_filter").set_value("recepcion_system").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"1")
        self.assertEqual(app.metric[2].value,"1")
        app.text_input(key="name_filter").set_value("no-such-execution").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"0")
        self.assertIn("No hay coincidencias", [item.value for item in app.subheader])
        app.button(key="reset_filters").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"4")

    def test_search_accepts_partial_names_spaces_and_ids(self):
        app=self.app()
        app.text_input(key="name_filter").set_value("RECEPCIÓN model based").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"1")
        agent=next(i for i in self.wallet.history() if i.name=="recepcion_model_based")
        app.text_input(key="name_filter").set_value(agent.id[-10:]).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"1")
        self.assertEqual(app.selectbox(key="execution_id").value,agent.id)
        self.assertIn("Completada",app.selectbox(key="status_filter").options)

    def test_failed_filter_is_empty_without_hiding_it_as_success(self):
        app=self.app()
        app.selectbox(key="status_filter").set_value("failed").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value,"0")
        self.assertEqual(app.metric[1].value,"—")

    def test_failed_record_and_unknown_metrics_remain_visible(self):
        os.environ['AGENTIC_WALLET_MONITOR_S3']="s3://offline-dashboard-tests/failed-case/"
        try:
            app=self.app()
            self.assertEqual([m.value for m in app.metric[:4]],["1","—","—","1"])
            self.assertTrue(any("no se completó" in e.value for e in app.error))
            self.assertFalse(any("Hay ejecuciones sin datos de consumo" in e.value for e in app.info))
            self.assertNotIn("Ver cobertura de los datos", [e.label for e in app.expander])
            app.selectbox(key="status_filter").set_value("failed").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value,"1")
        finally:os.environ.pop('AGENTIC_WALLET_MONITOR_S3',None)

    def test_mismatched_scope_stops_before_history_reads(self):
        before=sum(c['service']=='s3' for c in calls())
        os.environ['AGENTIC_WALLET_MONITOR_EXPECTED_SCOPE']=json.dumps({'person':'other-person'})
        try:
            app=self.app()
            self.assertTrue(any("no coincide" in e.value for e in app.error))
            self.assertEqual(sum(c['service']=='s3' for c in calls()),before)
        finally:os.environ.pop('AGENTIC_WALLET_MONITOR_EXPECTED_SCOPE',None)


if __name__=='__main__':unittest.main(verbosity=2)
