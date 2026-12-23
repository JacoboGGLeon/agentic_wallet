# API pública — agentic-wallet 1.5.0

[Dos Wallets paso a paso](examples/Two_Wallets.ipynb) · [Inicio](README.md) · [Identidad y almacenamiento](PORTABILITY.md) · [Pruebas](TESTING.md)

En la [investigación de discrepancias](INVOICE_AUDIT.md), recupera el Environment con `reader.execution(execution_id).result()`. Su método `lineage().to_dict()` permite identificar cada llamada a la Tool. La lectura funciona sin reactivar la captura ni consumir solicitudes.

Con la pareja candidata actual, `precio.run(datos, context=menu)` y `await precio.arun(datos, context=menu)` aceptan `menu = toolkit.Context({"precio": 18})`. Wallet registra una sola raíz por llamada directa. La huella y las fuentes del contexto se recuperan en `execution.result().meta["context"]`. No incluyas secretos en los datos ni en las fuentes.

Usa `path=` o `s3=` para elegir un destino en `configure`, `activate`, `open` y `capture`. En las operaciones con sesión, `session=` configura el acceso a S3. La inferencia se configura en el actor.

`budget.protect(provider=..., endpoint=None)` añade un contexto de protección
de solicitudes para `openai-runtime`, `ollama-runtime`, `vllm-runtime` y `bedrock-runtime`
(IAM o API key). Lee [PORTABILITY.md](PORTABILITY.md) para identidad,
alcance por proceso, rutas y garantías del contador.

Con Systems 2.2.0, protege vLLM con el mismo endpoint del runtime. Por defecto se usa
`http://127.0.0.1:8000/v1`. El guard cubre HTTPX y botocore en este proceso.
Las llamadas HTTP directas, incluidas las de Doctor, quedan fuera. Para Python
sin inferencia basta la captura. Wallet también admite Systems 2.1.10 y 2.1.11.

La entrada es `agentic_wallet`. Tras abrir o activar la wallet, las operaciones
de uso habitual parten de un único objeto `Wallet`. Los argumentos de
configuración son keyword-only. No se requieren imports de submódulos.

```python
import boto3
import agentic_wallet as walletkit

wallet = walletkit.activate()  # destino S3 ya configurado en ADA
session = boto3.Session(region_name="us-east-1")
budget = wallet.budget(
    name="recepciones-cuatro-soluciones-v1", limit=30, session=session,
    spec={"model": "amazon.nova-pro-v1:0", "region": "us-east-1", "max_tokens": 650},
)
budget.check_available()
budget.status()
```

## Captura por destino

Con Systems 2.2.0 se registran también Tool.run y Tool.arun independientes. Las operaciones anidadas pertenecen a su raíz. En 2.1.10 y 2.1.11 se conserva el alcance anterior.

```python
import agentic_wallet as walletkit

personal = walletkit.Wallet(path="./personal")
research = walletkit.Wallet(path="./research")
personal.activate()
try:
    with research:
        result = system.run(inputs)
    assert research.execution(result.execution_id).evidence() == result.evidence()
finally:
    personal.deactivate()
```

El ejemplo presupone un System y entradas definidos. Construir un objeto resuelve destino e identidad, sin activar captura. Usa un solo destino global. Al salir de un bloque se restaura el anterior incluso ante errores. Cada tarea hereda el contexto al crearse. En un hilo nuevo usa un bloque explícito o propaga el contexto. Una ejecución iniciada mantiene su destino hasta finalizar. Los lectores de `walletkit.open()` rechazan la activación.

### Qué queda en el historial

En [Dos Wallets](examples/Two_Wallets.ipynb) puedes elegir una consulta de la Skill sin ejecutar las otras dos. Para automatizar una secuencia, conecta las Tools como nodos de un Graph en Systems. Una llamada interna a otra Tool no crea un nodo en el grafo exterior. Wallet conserva la trayectoria registrada por Systems. Al leerla, distingue los pasos de la venta de las consultas posteriores.

## Presupuesto y recuperación

`with budget:` protege en el proceso las rutas predeterminadas de los cuatro proveedores. Una reserva cubre un intento incluso con protección anidada del mismo presupuesto. Para destinos personalizados, anida `with budget.protect(provider=..., endpoint=...):`. El modo global rechaza POST de HTTPX sin cobertura y peticiones de modelos Bedrock no cubiertas. Esto incluye POST de HTTPX ajenos al modelo. Otros transportes y procesos quedan fuera. Mantén el contexto hasta que terminen los trabajadores.

`wallet.latest(name=None, status=None)` devuelve la última raíz según el orden de history o `None`. `execution.result()` reconstruye el RunResult únicamente si su evidencia se conserva al exportar. Ante `CaptureError`, consulta `execution.evidence()` sin repetir la ejecución. No hay escritura ni inferencia al reconstruir.

## CLI

[Instala la pareja compatible](README.md#installation) desde el índice, archivos locales o el repositorio.
Puedes sustituir `agentic-wallet` por `python -m agentic_wallet.cli`.

| Comando | Comportamiento |
| --- | --- |
| `configure --path ./mi-wallet --timezone UTC` | Guarda el destino local absoluto y la zona. La zona predeterminada es America/Mexico_City. |
| `configure --s3 s3://bucket/prefijo/` | Sustituye el destino por un prefijo autorizado. Elige una sola opción entre `--s3` y `--path`. |
| `doctor` | Muestra un JSON de identidad, destino, modo y captura. Abre en lectura. S3 puede requerir consultas de identidad a AWS. |
| `monitor --port 8767` | Requiere el extra monitor. Acepta puertos 1024–65535 y `--base-url` para la ruta de Jupyter. Detén el servicio con Ctrl+C. |

Usa `AGENTIC_WALLET_CONFIG` para aislar la configuración. Sin destino
explícito se busca primero S3 en el entorno y en el archivo, después la
ruta local en el entorno y en el archivo. Para usar almacenamiento local,
retira cualquier selección de S3. La clave histórica `Destino S3` también
puede contener una URI local. Comparte el diagnóstico solo tras revisar
las rutas y la identidad. Ningún comando realiza inferencia.

## Objetos y resultados

| Operación | Devuelve | Efecto |
|---|---|---|
| `walletkit.configure(path=..., timezone=...)` o `configure(s3=..., timezone=...)` | `Path` | Guarda solo destino y zona |
| `walletkit.activate(...)` | `Wallet` | Habilita captura en el proceso |
| `walletkit.open(...)` | `Wallet` | Solo lectura; no activa captura |
| `walletkit.capture(...)` | contexto de `Wallet` | Captura dentro del bloque |
| `wallet.history(...)` | `History` | Consulta raíces únicas |
| `wallet.execution(execution_id)` | `Execution` | Consulta raíz o participante |
| `wallet.record(kind=..., payload=..., source_ref=None)` | `RecordReceipt` | Guarda un registro explícito en la wallet de escritura |
| `wallet.usage(...)` | `Usage` | Consulta consumo sin duplicar hijos |
| `wallet.status()` | informe `Status` | Muestra estado del handle |
| `wallet.budget(name=..., limit=..., session=None, spec=None)` | `Budget` | Crea o recupera configuración persistente |
| `wallet.detach_budget(session=...)` | `bool` | Retira su conexión de presupuesto |
| `wallet.monitor(...)` | `Monitor` | Abre monitor local de lectura |
| `wallet.deactivate()` | `None` | Detiene nuevas capturas; conserva consultas |

## Contrato de Budget

`name` es un identificador explícito; `limit` es un entero positivo. Ambos,
junto con el ID, son de solo lectura. La misma configuración devuelve el mismo
handle en esa wallet y reutiliza las reservas en el destino local o S3.

`spec` es un diccionario JSON opcional de metadatos inmutables. Describe el
presupuesto: no configura ni restringe por sí mismo el modelo, la región o los
tokens. Esos parámetros se configuran en el runtime del SDK. El límite se aplica
a los intentos protegidos, incluidos fallos y reintentos. Usa
`with budget.protect(provider=..., endpoint=...):` durante toda la ejecución.
La conexión mediante `session=` se aplica específicamente a Bedrock.

Vincular `session` es opcional. Si se proporciona, debe hacerse **antes de crear
los clientes o actores que usarán esa sesión**. La biblioteca instala el evento
de transporte; el notebook no registra callbacks. Una sesión tiene un presupuesto;
un presupuesto puede compartirse entre varias sesiones.

No se reemplaza silenciosamente un presupuesto de otra wallet, ni se cambia su
límite persistido. Para cambiar una conexión, retirar explícitamente la anterior,
configurar la nueva y crear clientes/actores nuevos. `detach_budget` invalida
también el callback copiado en clientes existentes, sin borrar reservas. Una
reserva ya iniciada puede terminar. `deactivate()` no retira el presupuesto.

| Operación | Devuelve | Escribe en el destino |
|---|---|---|
| `budget.used()` | `int` | No |
| `budget.remaining()` | `int` | No |
| `budget.status()` | `BudgetStatus` | No |
| `budget.check_available(minimum=1)` | `None` o error | No |
| `budget.reserve()` | URI `str` | Sí; uso manual avanzado |

`check_available` es una comprobación previa, no una reserva. Otra ejecución
puede consumir capacidad después de comprobarla. El límite depende de la reserva
en el destino configurado. No hay reinicio automático.

`BudgetStatus` es un snapshot inmutable con `id`, `name`, `limit`, `used`,
`remaining` y `exhausted`. Sus claves de exportación son estables en inglés;
la presentación Rich usa etiquetas en español. Mostrarlo o exportarlo no repite
consultas. Lo mismo aplica a los informes de histórico, consumo y ejecución.

```python
report = budget.status()
report.remaining
report.to_dict()
report.to_json()
report.show()
```

## Fallos explícitos y compatibilidad

- `agentic_wallet.BudgetExceeded`: no hay capacidad para la reserva o el mínimo.
- `agentic_wallet.ReadOnlyError`: la operación requiere una wallet de escritura.
- `agentic_wallet.ScopeChangedError`: cambió la identidad o el Space.
- `agentic_wallet.ConfigurationError`: conexión/configuración incompatible.
- `ValueError` / `TypeError`: argumentos inválidos antes de persistir.
- `agentic_wallet.RecordingError`: fallo de captura/persistencia con etapa explícita.

`agentic_wallet.Budget`, `BudgetStatus` y `BudgetExceeded` son tipos públicos.
El import anterior `agentic_wallet.budget.RequestBudget` sigue siendo compatible
como alias de `Budget`, pero no es necesario en código nuevo. Los registros y
presupuestos de 1.2.x siguen siendo legibles. No se migra ni elimina el histórico.
