"""Real Streamlit/browser/WebSocket via a local path-stripping proxy. AWS remains fake."""
from pathlib import Path
import asyncio
import importlib.util
import json
import os
import socket
import tempfile
import threading
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=Path(os.environ.get('REVIEW_VALIDATION_DIR', ROOT/'validation'))
receipt=json.loads((OUTPUT/'test-context.json').read_text())
os.environ.update(AWS_ACCESS_KEY_ID='offline-test',AWS_SECRET_ACCESS_KEY='offline-test',
                  AWS_EC2_METADATA_DISABLED='true',AWS_DEFAULT_REGION='us-east-1',
                  REVIEW_AWS_DIR=receipt['test_aws_directory'],REVIEW_STUDIO_METADATA=receipt['test_metadata'],
                  AGENTIC_WALLET_CONFIG=receipt['test_config'])
import aws_stub
aws_stub.install()
import agentic_wallet
from tornado.web import Application
from tornado.websocket import WebSocketHandler,websocket_connect
from tornado.httpclient import HTTPRequest,AsyncHTTPClient
from tornado.ioloop import IOLoop
from playwright.sync_api import sync_playwright,expect


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));return sock.getsockname()[1]


def counts():
    calls=[json.loads(line) for line in (Path(os.environ['REVIEW_AWS_DIR'])/'calls.jsonl').read_text().splitlines()]
    return (sum(c['service']=='bedrock-runtime' for c in calls),sum(c['operation']=='PutObject' for c in calls))


app_port=port();proxy_port=port();prefix=f'/jupyterlab/default/proxy/{app_port}/'
ready=threading.Event();proxy={};forwarded={'http':0,'websocket':0}


class Proxy(WebSocketHandler):
    def initialize(self):self.upstream=None;self.pending=[]
    def check_origin(self,origin):return True  # Test-only loopback proxy, not production authentication.
    def select_subprotocol(self,protocols):return protocols[0] if protocols else None
    async def get(self,path):
        if self.request.headers.get('Upgrade','').lower()=='websocket':
            return await super().get(path)
        forwarded['http']+=1
        headers={k:v for k,v in self.request.headers.items() if k.lower() not in {'host','connection','accept-encoding'}}
        headers['Accept-Encoding']='identity'
        uri=f'http://127.0.0.1:{app_port}/'+path
        if self.request.query:uri+='?'+self.request.query
        response=await AsyncHTTPClient().fetch(HTTPRequest(uri,headers=headers,follow_redirects=False),raise_error=False)
        self.set_status(response.code)
        for k,v in response.headers.get_all():
            if k.lower() not in {'transfer-encoding','content-length','content-encoding','connection'}:self.set_header(k,v)
        self.finish(response.body)
    async def open(self,path):
        forwarded['websocket']+=1
        headers={k:v for k,v in self.request.headers.items() if k.lower() in {'origin','cookie'}}
        uri=f'ws://127.0.0.1:{app_port}/'+path
        if self.request.query:uri+='?'+self.request.query
        protocols=[x.strip() for x in self.request.headers.get('Sec-WebSocket-Protocol','').split(',') if x.strip()]
        self.upstream=await websocket_connect(HTTPRequest(uri,headers=headers),subprotocols=protocols)
        for message in self.pending:self.upstream.write_message(message,binary=isinstance(message,bytes))
        self.pending=[]
        IOLoop.current().spawn_callback(self.relay)
    async def relay(self):
        while True:
            message=await self.upstream.read_message()
            if message is None:break
            await self.write_message(message,binary=isinstance(message,bytes))
        self.close()
    def on_message(self,message):
        if self.upstream is None:self.pending.append(message)
        else:self.upstream.write_message(message,binary=isinstance(message,bytes))
    def on_close(self):
        if self.upstream is not None:self.upstream.close()


def run_proxy():
    asyncio.set_event_loop(asyncio.new_event_loop())
    loop=IOLoop.current();server=Application([(prefix+r'(.*)',Proxy)]).listen(proxy_port,address='127.0.0.1')
    proxy.update(loop=loop,server=server);ready.set();loop.start()


# A temporary sitecustomize equips only the test subprocess with the simulated AWS transport.
bootstrap=Path(tempfile.mkdtemp(prefix='agentic-wallet-browser-'))
(bootstrap/'sitecustomize.py').write_text('import os\nif os.environ.get("COVERAGE_PROCESS_START"):\n    import coverage; coverage.process_startup()\nimport aws_stub\naws_stub.install()\n')
os.environ['PYTHONPATH']=os.pathsep.join([str(bootstrap),str(ROOT/'tests'),os.environ.get('PYTHONPATH','')])
wallet=agentic_wallet.open();before=counts()
monitor=wallet.monitor(port=app_port)
assert wallet.monitor(port=app_port) is monitor
thread=threading.Thread(target=run_proxy,daemon=True);thread.start();assert ready.wait(10)
errors=[]
try:
    with sync_playwright() as playwright:
        options = {'headless': True, 'args': ['--no-first-run', '--disable-background-networking']}
        if os.environ.get('BROWSER_EXECUTABLE'):
            options['executable_path'] = os.environ['BROWSER_EXECUTABLE']
        browser=playwright.chromium.launch(**options)
        page=browser.new_page(viewport={'width':1440,'height':1050},device_scale_factor=1)
        page.on('pageerror',lambda error:errors.append(str(error)))
        page.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname in {'127.0.0.1','localhost'} else route.abort())
        response=page.goto(f'http://127.0.0.1:{proxy_port}'+prefix,wait_until='domcontentloaded')
        assert response.status==200
        expect(page.get_by_role('heading',name='Mi wallet')).to_be_visible(timeout=60000)
        expect(page.get_by_test_id('stMetric').first).to_contain_text('4')
        expect(page.locator('[data-testid="stSidebar"] img')).to_be_visible()
        assert page.locator('[data-testid="stSidebar"] img').evaluate('(img) => img.complete && img.naturalWidth > 0')
        assert page.title() == 'Mi wallet · Agentic Systems Wallet' 
        expect(page.get_by_text('Agentic Systems Wallet · Tu memoria de actividad',exact=True)).to_be_attached()
        expect(page.locator('[data-testid="stDataFrame"] canvas').first).to_be_visible(timeout=30000)
        page.screenshot(path=str(OUTPUT/'monitor-overview.png'),full_page=False)
        page.get_by_role('tab',name='Histórico',exact=True).click()
        expect(page.get_by_role('heading',name='Tu histórico')).to_be_visible()
        page.screenshot(path=str(OUTPUT/'monitor-history.png'),full_page=True)
        page.get_by_role('tab',name='Actividad',exact=True).click()
        expect(page.get_by_role('heading',name='Quién participó')).to_be_visible()
        graph=page.locator('[data-testid="stGraphVizChart"]')
        expect(graph).to_be_visible(timeout=30000)
        expect(graph.locator('svg')).to_be_visible(timeout=30000)
        expect(graph.locator('svg')).to_contain_text('·')
        page.get_by_role('heading',name='Explora una ejecución').scroll_into_view_if_needed()
        page.screenshot(path=str(OUTPUT/'monitor-activity.png'),full_page=True)
        assert page.locator('[data-testid="stChatInput"]').count()==0
        assert forwarded['websocket']>=1
        # A fresh mobile session uses the native collapsed sidebar and 2x2 KPI grid.
        mobile=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
        mobile.on('pageerror',lambda error:errors.append(str(error)))
        mobile.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname in {'127.0.0.1','localhost'} else route.abort())
        mobile.goto(f'http://127.0.0.1:{proxy_port}'+prefix,wait_until='domcontentloaded')
        expect(mobile.get_by_role('heading',name='Mi wallet',exact=True)).to_be_visible(timeout=60000)
        mobile.get_by_role('tab',name='Resumen',exact=True).click()
        cards=mobile.locator('.st-key-wallet_metrics').get_by_test_id('stMetric')
        expect(cards).to_have_count(4,timeout=30000)
        for index in range(3):
            expect(cards.nth(index)).to_be_visible()
        # Read one layout snapshot after the asynchronous mobile rerender is visible.
        first,second,third=cards.evaluate_all('''elements => elements.slice(0, 3).map(element => {
            const rect = element.getBoundingClientRect();
            return {y: rect.y, width: rect.width, height: rect.height};
        })''')
        assert all(box['width']>0 and box['height']>0 for box in (first,second,third))
        assert abs(first['y']-second['y'])<3,(first,second)
        assert third['y']>first['y']+20,(first,third)
        assert mobile.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
        mobile.screenshot(path=str(OUTPUT/'monitor-mobile.png'),full_page=False)
        browser.close()
    assert not errors,errors
    assert counts()==before,(before,counts())
    from importlib.metadata import version
    import hashlib
    wheel=Path(os.environ.get('AGENTIC_REVIEW_WALLET_WHEEL', ROOT.parent / f"release-dist/agentic_wallet-{version('agentic-wallet')}-py3-none-any.whl"))
    result={'wallet_version':version('agentic-wallet'),'wallet_wheel_sha256':hashlib.sha256(wheel.read_bytes()).hexdigest(),'passed':True,'real_streamlit_server':True,'proxy_path':prefix,'proxy_http_requests':forwarded['http'],
            'proxy_websocket_connections':forwarded['websocket'],'browser':'Chrome/Playwright',
            'page_errors':errors,'dashboard_added_model_requests':0,'dashboard_added_s3_writes':0,
            'ada_proxy_authentication':'not tested; test proxy is loopback only'}
    (OUTPUT/'browser-receipt.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
finally:
    monitor.stop()
    if proxy:
        proxy['loop'].add_callback(proxy['server'].stop)
        proxy['loop'].add_callback(proxy['loop'].stop)
        thread.join(5)
