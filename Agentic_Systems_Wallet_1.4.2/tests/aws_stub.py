"""Test-only AWS HTTP simulator with JSON fixtures. Production persistence is S3."""
import base64,contextlib,io,json,os
try:
    import fcntl
except ImportError:
    # Test dependency only; preserve process-safe locks on Windows too.
    import portalocker
    class fcntl:
        LOCK_EX = portalocker.LOCK_EX
        LOCK_UN = portalocker.LOCK_UN
        @staticmethod
        def flock(file, operation):
            if operation == fcntl.LOCK_UN:
                portalocker.unlock(file)
            else:
                portalocker.lock(file, operation)
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,unquote
from xml.sax.saxutils import escape

class Raw:
    def __init__(self,body):self.body=io.BytesIO(body)
    def read(self,amt=None):return self.body.read(amt)
    def stream(self,amt=None,decode_content=False):
        while True:
            data=self.body.read(amt or 65536)
            if not data:break
            yield data
    def close(self):self.body.close()

class Store:
    def __init__(self,path):self.path=Path(path);self.path.mkdir(parents=True,exist_ok=True)
    @contextlib.contextmanager
    def data(self):
        with (self.path/'lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            file=self.path/'objects.json'
            data=json.loads(file.read_text()) if file.exists() else {}
            try:yield data
            finally:
                # Every simulator reader holds this lock too. A locked rewrite
                # avoids Windows sharing violations during os.replace.
                file.write_text(json.dumps(data))
                fcntl.flock(lock,fcntl.LOCK_UN)
    def log(self,service,operation,body):
        with (self.path/'calls.jsonl').open('a') as file:
            fcntl.flock(file,fcntl.LOCK_EX);file.write(json.dumps({'service':service,'operation':operation,'body':body})+'\n');fcntl.flock(file,fcntl.LOCK_UN)
    def put(self,bucket,key,body):
        with self.data() as data:
            ident=bucket+'\n'+key
            if ident in data:return False
            data[ident]={'bucket':bucket,'key':key,'body':base64.b64encode(body).decode(),'modified':datetime.now(timezone.utc).isoformat()}
            return True
    def get(self,bucket,key):
        with self.data() as data:
            row=data.get(bucket+'\n'+key)
            return base64.b64decode(row['body']) if row else None
    def list(self,bucket,prefix):
        with self.data() as data:return sorted([dict(row) for row in data.values() if row['bucket']==bucket and row['key'].startswith(prefix)],key=lambda row:row['key'])


def install():
    import boto3.session
    from botocore.awsrequest import AWSResponse
    store = Store(os.environ["REVIEW_AWS_DIR"])
    original = boto3.session.Session.client
    def response(request, service, operation):
        body = request.body or b""
        if hasattr(body, "read"): body = body.read()
        if any("aws-chunked" in str(v).lower() for k,v in request.headers.items() if str(k).lower()=="content-encoding"):
            stream=io.BytesIO(body); chunks=[]
            while True:
                length=int(stream.readline().strip().split(b";",1)[0],16)
                if not length: break
                chunks.append(stream.read(length)); assert stream.read(2)==b"\r\n"
            body=b"".join(chunks)
        if isinstance(body, bytes): body=body.decode()
        store.log(service,operation,body)
        status=200; ctype="application/json"; headers={}
        if service=="sts" and operation=="GetCallerIdentity":
            ctype="text/xml"
            out='<GetCallerIdentityResponse xmlns="https://sts.amazonaws.com/doc/2011-06-15/"><GetCallerIdentityResult><Arn>arn:aws:sts::123456789012:assumed-role/ADATest/zz00001</Arn><UserId>TEST:zz00001</UserId><Account>123456789012</Account></GetCallerIdentityResult></GetCallerIdentityResponse>'
        elif service=="s3":
            u=urlsplit(request.url); bucket=u.netloc.split(".s3")[0]; key=unquote(u.path.lstrip("/")); ctype="application/xml"
            if operation=="PutObject":
                created=store.put(bucket,key,body.encode());status=200 if created else 412
                out='' if created else '<Error><Code>PreconditionFailed</Code><Message>Exists</Message></Error>'
                headers['etag']='"offline"'
            elif operation=="GetObject":
                out=store.get(bucket,key);ctype="application/json"
                if out is None: status=404;out='<Error><Code>NoSuchKey</Code></Error>';ctype="application/xml"
            elif operation=="ListObjectsV2":
                prefix=parse_qs(u.query).get("prefix",[""])[0];rows=store.list(bucket,prefix)
                contents=''.join(f'<Contents><Key>{escape(r["key"])}</Key><LastModified>{r["modified"]}</LastModified><Size>{len(base64.b64decode(r["body"]))}</Size></Contents>' for r in rows)
                out=f'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Name>{bucket}</Name><Prefix>{escape(prefix)}</Prefix><IsTruncated>false</IsTruncated>{contents}</ListBucketResult>'
            else: raise AssertionError(operation)
        elif service=="bedrock-runtime" and operation=="Converse":
            assert "amazon.nova-pro-v1" in unquote(request.url)
            req=json.loads(body)
            first=req["messages"][0]["content"][0]["text"]
            sintesis = None
            if first.startswith("BedrockRuntime final synthesis instruction:"):
                sintesis=json.loads(first[first.index("{"):])
                entrada=json.loads(sintesis["original_prompt"])
            else:
                entrada=json.loads(first)
            results=[b["toolResult"] for m in req["messages"] for b in m.get("content",[]) if "toolResult" in b]
            tools=req.get("toolConfig",{}).get("tools",[])
            def datos_tool(indice):
                if sintesis is not None:
                    return sintesis["tool_evidence"][indice]["output"]["data"]
                return results[indice]["content"][0]["json"]["data"]
            if tools and len(results)<2:
                from uuid import uuid4
                if not results:
                    name="conciliar_recepcion"
                    args={k:entrada[k] for k in ("esperadas","recibidas","precio_unitario_centavos")}
                else:
                    name="recomendar_accion";args={"diferencia":datos_tool(0)["diferencia"]}
                assert name in [t["toolSpec"]["name"] for t in tools]
                content=[{"toolUse":{"toolUseId":"test-"+str(uuid4()),"name":name,"input":args}}]
                reason="tool_use"
            else:
                system=" ".join(v.get("text","") for v in req.get("system",[]))
                marker="Return a JSON object satisfying this JSON Schema:"
                schema=json.JSONDecoder().raw_decode(system.split(marker,1)[1].lstrip())[0]
                respuesta={"explicacion":"[SIMULADO] Revisa la diferencia y sigue la acción recomendada. No se contactó al proveedor."}
                if "diferencia" in schema["properties"]:
                    respuesta.update(datos_tool(0));respuesta.update(datos_tool(1))
                else:
                    # Writers get real deterministic results in the request's input state.
                    assert entrada["diferencia"] == entrada["recibidas"]-entrada["esperadas"]
                    assert entrada["valor_recibido_centavos"] == entrada["recibidas"]*entrada["precio_unitario_centavos"]
                    assert entrada["accion"]
                content=[{"text":json.dumps(respuesta,ensure_ascii=False)}];reason="end_turn"
            out={"output":{"message":{"role":"assistant","content":content}},"stopReason":reason,
                 "usage":{"inputTokens":30,"outputTokens":15,"totalTokens":45},"metrics":{"latencyMs":1}}
        else: raise AssertionError((service,operation))
        if isinstance(out,dict): out=json.dumps(out,ensure_ascii=False).encode()
        elif isinstance(out,str): out=out.encode()
        headers.update({"content-type":ctype,"content-length":str(len(out))})
        return AWSResponse(request.url,status,headers,Raw(out))
    def client(self,service,*args,**kwargs):
        result=original(self,service,*args,**kwargs)
        def observe(request,event_name,**_): request._offline_event_name=event_name
        result.meta.events.register("before-send.*",observe)
        result._endpoint.http_session.send=lambda request: response(request,service,request._offline_event_name.rsplit(".",1)[-1])
        return result
    boto3.session.Session.client=client
    import agentic_wallet._storage
    agentic_wallet._storage._STUDIO_METADATA=Path(os.environ["REVIEW_STUDIO_METADATA"])
