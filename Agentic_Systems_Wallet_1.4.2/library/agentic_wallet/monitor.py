"""Local read-only dashboard launcher. Uses the authenticated Studio/Jupyter proxy."""
from dataclasses import dataclass
from html import escape
from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler
import importlib.util
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

_LOCK=RLock()
_SERVERS={}


def proxy_url(port,base_url=None):
    base=base_url or os.environ.get("JUPYTERHUB_SERVICE_PREFIX") or os.environ.get("JUPYTER_SERVER_BASE_URL") or "/jupyterlab/default/"
    if not isinstance(base,str):raise ValueError("base_url must be a Jupyter base path or HTTPS URL")
    parsed=urlsplit(base)
    if parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError("Use a plain Jupyter base URL, without credentials, query or fragment")
    if parsed.scheme and (parsed.scheme not in {"http","https"} or not parsed.netloc):raise ValueError("Invalid Jupyter URL")
    if base.startswith("//") or (not parsed.scheme and not base.startswith("/")):raise ValueError("Jupyter base path must start with /")
    if any(part in {".",".."} for part in parsed.path.split("/")):raise ValueError("Invalid Jupyter base path")
    return base.rstrip("/")+f"/proxy/{port}/"


@dataclass
class Monitor:
    url: str
    local_url: str
    log_path: str
    _process: object
    _key: tuple

    @property
    def running(self):return self._process.poll() is None

    def stop(self):
        with _LOCK:
            if self.running:
                self._process.terminate()
                try:self._process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._process.kill();self._process.wait(timeout=5)
            if _SERVERS.get(self._key) is self:_SERVERS.pop(self._key,None)

    def _repr_html_(self):
        return ('<div style="padding:20px;border:1px solid #dce3ef;border-radius:14px;max-width:680px;'
                'font-family:system-ui;background:#f6f8fc;color:#14213d">'
                '<strong style="font-size:18px">Agentic Systems Wallet · Monitor</strong>'
                '<p>Recupera tus resultados y explora la actividad de tu wallet.</p>'
                f'<a href="{escape(self.url,quote=True)}" target="_blank" rel="noopener noreferrer" '
                'style="display:inline-block;padding:11px 18px;border-radius:9px;background:#2459e0;'
                'color:white;text-decoration:none;font-weight:600">Abrir monitor ↗</a></div>')

    def show(self):
        try:
            from IPython import get_ipython
            if get_ipython() is not None:
                from IPython.display import HTML,display
                display(HTML(self._repr_html_()));return
        except ImportError:pass
        from rich import print
        print(f"[bold]agentic_wallet · Monitor[/bold]\n{self.url}\nLocal: {self.local_url}")

    def __repr__(self):return f"Monitor(url={self.url!r}, running={self.running})"


def launch(wallet,*,port=8767,base_url=None):
    if type(port) is not int or not 1024<=port<=65535:raise ValueError("port must be between 1024 and 65535")
    if importlib.util.find_spec("streamlit") is None:
        raise RuntimeError("Install the dashboard extra first: pip install 'agentic-wallet[monitor]'")
    wallet._validate_scope()
    url=proxy_url(port,base_url)
    local_path = getattr(wallet._store, '_root', None)
    if local_path is not None and base_url is None and not (os.environ.get('JUPYTERHUB_SERVICE_PREFIX') or os.environ.get('JUPYTER_SERVER_BASE_URL')):
        url = f'http://127.0.0.1:{port}/'
    expected={"location":wallet.location,"person":wallet.identity.person,
              "domain":wallet.identity.domain,"space":wallet.identity.space}
    key=(wallet.location,wallet.timezone,port,url)
    with _LOCK:
        previous=_SERVERS.get(key)
        if previous is not None and previous.running:return previous
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1",port))==0:
                raise RuntimeError(f"Port {port} is already in use. Choose another port; the existing service was not stopped.")
        log_dir=Path(tempfile.mkdtemp(prefix="agentic-wallet-monitor-"))
        log=log_dir/"streamlit.log"
        app=Path(__file__).with_name("_monitor_app.py")
        env=dict(os.environ)
        env.pop('AGENTIC_WALLET_MONITOR_S3', None)
        env.pop('AGENTIC_WALLET_MONITOR_PATH', None)
        env['AGENTIC_WALLET_MONITOR_PATH' if local_path is not None else 'AGENTIC_WALLET_MONITOR_S3'] = str(local_path) if local_path is not None else wallet._store._base_uri
        env.update(AGENTIC_WALLET_MONITOR_TIMEZONE=wallet.timezone,
                   AGENTIC_WALLET_MONITOR_EXPECTED_SCOPE=json.dumps(expected))
        # Use the same interpreter/install. Borrowed sessions/credential objects are not serialized.
        args=[sys.executable,"-m","streamlit","run",str(app),"--server.address=127.0.0.1",
              f"--server.port={port}","--server.headless=true","--browser.gatherUsageStats=false",
              "--server.fileWatcherType=none","--global.developmentMode=false","--client.toolbarMode=minimal",
              "--theme.base=light","--theme.primaryColor=#315fe9","--theme.backgroundColor=#f5f7fc",
              "--theme.secondaryBackgroundColor=#ffffff","--theme.textColor=#142643",
              "--theme.sidebar.backgroundColor=#101d37","--theme.sidebar.secondaryBackgroundColor=#213554",
              "--theme.sidebar.textColor=#e8eefb"]
        parsed=urlsplit(url)
        if parsed.hostname:
            args.append("--browser.serverAddress="+parsed.hostname)
        with log.open("w") as output:
            process=subprocess.Popen(args,env=env,stdout=output,stderr=subprocess.STDOUT)
        handle=Monitor(url,f"http://127.0.0.1:{port}/",str(log),process,key)
        opener=build_opener(ProxyHandler({}))
        deadline=time.monotonic()+20
        try:
            while time.monotonic()<deadline:
                if not handle.running:raise RuntimeError(f"Streamlit stopped. See {log}")
                try:
                    with opener.open(handle.local_url+"_stcore/health",timeout=1) as response:
                        if response.status==200:break
                except OSError:pass
                time.sleep(.15)
            else:raise RuntimeError(f"Streamlit did not become ready. See {log}")
        except BaseException:
            handle.stop();raise
        _SERVERS[key]=handle
        return handle
