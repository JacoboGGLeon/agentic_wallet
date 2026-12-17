# API pública — agentic-wallet 1.4.1

La API de 1.3.0 se conserva. Las entradas `configure`, `activate`, `open` y
`capture` aceptan ahora `path=` como alternativa excluyente a `s3=`. `session=`
configura solo el acceso S3; no es la sesión del proveedor de inferencia.

`budget.protect(provider=..., endpoint=None)` añade un contexto de protección
de solicitudes para `openai-runtime`, `ollama-runtime` y `bedrock-runtime`
(IAM o API key). Lee [PORTABILITY.md](PORTABILITY.md) para identidad,
alcance por proceso, rutas y garantías del contador.

La entrada es `agentic_wallet`. Tras abrir o activar la wallet, las operaciones
de uso habitual parten de un único objeto `Wallet`. Los argumentos de
configuración son keyword-only. No se requieren imports de submódulos.

```python
import boto3
import agentic_wallet

wallet = agentic_wallet.activate()  # destino S3 ya configurado en ADA
session = boto3.Session(region_name="us-east-1")
budget = wallet.budget(
    name="recepciones-cuatro-soluciones-v1", limit=30, session=session,
    spec={"model": "amazon.nova-pro-v1:0", "region": "us-east-1", "max_tokens": 650},
)
budget.check_available()
budget.status()
```

## Objetos y resultados

| Operación | Devuelve | Efecto |
|---|---|---|
| `agentic_wallet.configure(s3=..., timezone=...)` | `Path` | Guarda destino y zona; no credenciales |
| `agentic_wallet.activate(...)` | `Wallet` | Habilita captura en el proceso |
| `agentic_wallet.open(...)` | `Wallet` | Solo lectura; no activa captura |
| `agentic_wallet.capture(...)` | contexto de `Wallet` | Captura dentro del bloque |
| `wallet.history(...)` | `History` | Consulta raíces únicas |
| `wallet.execution(id)` | `Execution` | Consulta raíz o participante |
| `wallet.usage(...)` | `Usage` | Consulta consumo sin duplicar hijos |
| `wallet.status()` | informe `Status` | Muestra estado del handle |
| `wallet.budget(name=..., limit=..., session=None, spec=None)` | `Budget` | Crea o recupera configuración persistente |
| `wallet.detach_budget(session=...)` | `bool` | Retira su conexión de presupuesto |
| `wallet.monitor(...)` | `Monitor` | Abre monitor local de lectura |
| `wallet.deactivate()` | `None` | Detiene nuevas capturas; conserva consultas |

## Contrato de Budget

`name` es un identificador explícito; `limit` es un entero positivo. Ambos,
junto con el ID, son de solo lectura. La misma configuración devuelve el mismo
handle en esa wallet y reutiliza las reservas guardadas en S3.

`spec` es un diccionario JSON opcional de metadatos inmutables. Describe el
presupuesto: no configura ni restringe por sí mismo el modelo, la región o los
tokens. Esos parámetros se configuran en el runtime del SDK. El límite se aplica
a los intentos Bedrock de la sesión vinculada, incluidos fallos y reintentos.

Vincular `session` es opcional. Si se proporciona, debe hacerse **antes de crear
los clientes o actores que usarán esa sesión**. La biblioteca instala el evento
de transporte; el notebook no registra callbacks. Una sesión tiene un presupuesto;
un presupuesto puede compartirse entre varias sesiones.

No se reemplaza silenciosamente un presupuesto de otra wallet, ni se cambia su
límite persistido. Para cambiar una conexión, retirar explícitamente la anterior,
configurar la nueva y crear clientes/actores nuevos. `detach_budget` invalida
también el callback copiado en clientes existentes, sin borrar reservas. Una
reserva ya iniciada puede terminar. `deactivate()` no retira el presupuesto.

| Operación | Devuelve | Escribe en S3 |
|---|---|---|
| `budget.used()` | `int` | No |
| `budget.remaining()` | `int` | No |
| `budget.status()` | `BudgetStatus` | No |
| `budget.check_available(minimum=1)` | `None` o error | No |
| `budget.reserve()` | URI `str` | Sí; uso manual avanzado |

`check_available` es una comprobación previa, no una reserva. Otra ejecución
puede consumir capacidad después de comprobarla. La reserva condicional en S3
sigue siendo la autoridad del límite concurrente. No hay reinicio automático.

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
