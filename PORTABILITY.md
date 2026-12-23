# Wallet portable 1.5.0

[Primer ejemplo](README.md#from-zero-to-hero) · [API y CLI](API.md) · [Pruebas](TESTING.md)

La autenticación del proveedor de inferencia, la identidad de almacenamiento y
la ubicación del histórico son decisiones independientes. Este candidato no
modifica permisos IAM ni configura modelos o credenciales por el usuario.

| Entorno | Identidad para S3 | Alternativa sin AWS |
|---|---|---|
| ADA / Studio con identificador histórico | Persona + dominio + Space; misma ruta de 1.3.x | `path=` |
| Space privado personal | Propietario Studio, con namespace estable aunque no sea empleado | `path=` |
| Space compartido sin persona atribuible | Principal AWS/rol, identificado explícitamente como ámbito compartido | `path=` |
| Local | Principal AWS estable; no requiere metadata Studio | Identidad OS + máquina y permisos del directorio |

Los nombres de persona/rol son namespaces de almacenamiento, no sustituyen
autorización IAM/ACL. Dos usuarios que comparten un rol pueden compartir el
namespace de ese rol. Para aislamiento entre personas se necesitan principales
y permisos separados. Metadata Studio presente pero inválida falla explícitamente;
no se usa un fallback silencioso a otro ámbito.

## Almacenamiento

```python
import agentic_wallet as walletkit

# Local: no requiere STS, IAM ni SageMaker.
wallet = walletkit.activate(path="./mi-wallet")

# O S3 desde Studio, ADA o un equipo con acceso AWS configurado:
# wallet = walletkit.activate(s3="s3://mi-bucket/prefijo/", session=sesion_s3)
```

`s3=` y `path=` son excluyentes. `session=` en activate/open/capture configura
solo S3. `configure(path=...)` persiste el destino local;
`agentic-wallet configure --path ./mi-wallet` ofrece lo mismo en CLI.
`AGENTIC_WALLET_PATH` es la alternativa de entorno a `AGENTIC_WALLET_S3`.
Un argumento explícito tiene precedencia sobre el entorno/configuración.

El almacenamiento local conserva el mismo envelope de registros. Publica JSON
completo mediante rename atómico y bloqueo OS; las reservas nunca sobrescriben
un slot existente. Requiere un sistema de archivos con bloqueo y rename atómico
fiables; no se certifican carpetas sincronizadas/NFS sin sus propias pruebas.

## Intercambiar evidencia entre Windows y Studio

La misma URI base de S3 puede resolver a historiales distintos. Wallet
identifica el principal local y el dominio y espacio de Studio por separado.
Los presupuestos pertenecen a cada ámbito. Usa la misma identidad y espacio
para reabrir los registros originales. No copies el directorio interno de Wallet.

Para compartir un resultado sintético entre ámbitos, exporta solo la evidencia
que hayas revisado. En el proceso de origen usa el identificador de la ejecución
y un handle abierto en ese ámbito.

```python
import hashlib
import json
from pathlib import Path

evidence = wallet.execution(execution_id).evidence()
payload = json.dumps(evidence, sort_keys=True, allow_nan=False).encode("utf-8")
with Path("evidence.json").open("xb") as output:
    output.write(payload)
print(execution_id, hashlib.sha256(payload).hexdigest())
```

Transfiere el archivo por un canal autorizado. Si solo Studio tiene IAM,
sube el archivo a Studio y desde allí usa un prefijo de intercambio privado
en S3, separado de los registros de Wallet. Para el recorrido inverso,
descarga la exportación desde S3 en Studio y transfiérela a Windows.
En el destino compara con el identificador y el SHA-256 recibidos por
un canal de confianza independiente del archivo.

```python
import hashlib
import json
from pathlib import Path

payload = Path("evidence.json").read_bytes()
if hashlib.sha256(payload).hexdigest() != expected_sha256:
    raise ValueError("Unexpected file digest")
snapshot = json.loads(payload)
if snapshot["execution_id"] != expected_id:
    raise ValueError("Unexpected execution")
print(snapshot["ok"], snapshot["data"])
```

Esto verifica una copia, sin importar registros ni trasladar reservas.
La evidencia puede contener entradas y salidas sensibles. Limita el acceso
al archivo tanto en tránsito como en el destino.

## Presupuesto independiente del proveedor

```python
presupuesto = wallet.budget(name="experimento-v1", limit=10)

# Runtime y actor ya configurados con sus credenciales y modelo propios.
with presupuesto.protect(provider="openai-runtime"):
    resultado = agente_openai.run("Mi solicitud")

with presupuesto.protect(provider="ollama-runtime", endpoint=OLLAMA_ENDPOINT):
    resultado = agente_ollama.run("Mi solicitud")

# El mismo guard sirve para Bedrock con IAM o API key.
with presupuesto.protect(provider="bedrock-runtime"):
    resultado = agente_bedrock.run("Mi solicitud")
```

El guard coincide con una ruta de inferencia y reserva antes de cada intento de
transporte; incluye fallos, reintentos de SDK y redirecciones HTTPX. Usa HTTPX
para OpenAI/Ollama/vLLM y botocore para Bedrock. No lee ni exporta keys, headers o
cuerpos de solicitudes. Los endpoints deben ser URLs sin credenciales/query.
vLLM usa `http://127.0.0.1:8000/v1` por defecto. Si cambias la URL, usa el mismo `endpoint` en el runtime y en `budget.protect(provider="vllm-runtime", endpoint=url)`.
OpenAI usa `https://api.openai.com/v1` por defecto; Ollama usa
`http://127.0.0.1:11434`. Para proxies, Ollama cloud u otros endpoints hay que
declarar `endpoint=` con el mismo valor que usa el runtime. Bedrock sin endpoint
explícito coincide con los hosts estándar `bedrock-runtime` de AWS.

Para Ollama **local**, elegir un modelo descargado y usar explícitamente
`endpoint="http://127.0.0.1:11434/v1"` en el runtime y en el guard. Un tag
`:cloud` puede invocar un servicio remoto aunque se use localhost. Si hay una
key cloud en el entorno, `api_key="ollama"` es un placeholder local que evita
heredarla; el servidor local habitual no necesita una API key real.

El guard es **por proceso**, para incluir workers de SDK y clientes construidos
antes o durante el bloque. Toda inferencia coincidente en ese proceso comparte
el presupuesto mientras esté activo. No se activa para tráfico de catálogo,
salud, STS o S3. Otros procesos necesitan su propio bloque, aunque pueden usar
el mismo presupuesto persistido. Guards anidados del mismo handle no duplican
cargos; rutas solapadas con presupuestos diferentes se rechazan antes de enviar.

No salir del bloque mientras queden workers/streams activos: un timeout del
llamador no mata necesariamente al worker. El presupuesto es opt-in, no una
barrera de red frente a clientes personalizados que eviten esos transportes.
Reintentos internos de conexión configurados dentro de un transporte HTTPX
personalizado requieren instrumentación propia; usar sus valores por defecto.

El límite cuenta intentos, no dólares ni tokens. `spec` es metadata y no limita
modelo/región. La reserva persistida sigue siendo la autoridad concurrente;
`check_available()` no reserva. La API de 1.3 `session=...` sigue funcionando
para Bedrock, pero `protect()` también cubre sesiones creadas internamente por
el runtime y su autenticación API key.

## Captura y autenticación

Activar Wallet y ejecutar Agent/System/Environment conserva captura, lineage,
consultas y uso con cualquiera de esos proveedores. La API key del modelo no
concede acceso a S3. Para Bedrock IAM se pasa la sesión de inferencia al runtime;
para API key se configura el runtime/entorno con esa key. Para OpenAI/Ollama se
configuran sus endpoints y claves habituales. No incluyas claves en entradas, errores ni metadatos. Revisa los registros antes de compartirlos.

Comprobar `result.ok`, los errores y la evidencia persistida. Una respuesta
textual puede acompañar `result.data={}`: extraer y validar el ToolEnvelope
cuando se necesitan datos estructurados, sin inventar un resultado a partir
del texto. El monitor es de lectura y utiliza el mismo backend del handle.
