# Cambios

## 1.5.0

- Add the Tokyo bakery continuation: two Wallets, explicit recovery and reconciliation Tools, a second System, Eval, readable reports and persistent budgets. Verify the independent-process evidence offline.


- [Recorrido reproducible](README.md#from-zero-to-hero) de captura local, recuperación desde otro proceso y consulta del presupuesto.

- Compatibilidad con Systems 2.2.0, 2.1.11 y 2.1.10.
- Presupuestos persistentes para vllm-runtime sobre HTTPX en almacenamiento local y S3.
- Se conservan el formato de evidencia y los contadores existentes.

## 1.4.0

- SDK fijado a Agentic Systems 2.1.10 con evidencia de cada retry.
- Captura de compilados ejecutados directamente y Eval independientes como raíces.
- Índice inmutable por execution_id y caché por handle para recuperación S3.
- Skills, logo y documentación sincronizados con los artefactos nuevos.

- Identidad de almacenamiento independiente del proveedor/modelo: ADA conserva
  sus rutas históricas; SageMaker personal admite propietarios sin matrícula.
  Fuera de Studio, S3 usa un identificador estable del principal AWS.
- Un Space compartido sin persona atribuible usa un ámbito de principal/rol,
  etiquetado como tal, sin afirmar que identifica a una persona.
- Almacenamiento local con `path=`, sin credenciales AWS ni metadata Studio,
  con publicación atómica y bloqueo entre procesos para reservas concurrentes.
- `budget.protect(provider=..., endpoint=...)` limita intentos de OpenAI,
  Ollama y Bedrock IAM/API key mediante sus transportes HTTPX/botocore.
  El mismo presupuesto puede proteger distintas rutas y proveedores.
- Captura Agent/System/Environment independiente del mecanismo de autenticación
  del modelo; sesiones S3 y credenciales de inferencia permanecen separadas.
- Configuración, CLI y monitor admiten almacenamiento local.
- Compatibilidad con `wallet.budget(session=...)` de 1.3.0. Combinar el hook
  de sesión y el guard del mismo presupuesto no duplica las reservas.

Los guards son opt-in y por proceso: deben cubrir toda la vida del trabajo y
sus workers/streams. Protegen inferencia HTTPX/botocore en las rutas declaradas;
no son una barrera de red ni un límite monetario. Consultar PORTABILITY.md.

## 1.3.0

- Presupuestos desde `wallet.budget(name=..., limit=..., session=..., spec=...)`.
- El registro del evento Bedrock pertenece a la biblioteca y no al notebook.
  Repetir la misma configuración reutiliza el presupuesto y no duplica reservas.
- Cada sesión tiene un solo presupuesto: los cambios incompatibles se rechazan.
  `wallet.detach_budget(session=...)` retira únicamente el hook de esa wallet.
- `remaining()`, `status()` y `check_available(minimum=...)` permiten consultar
  capacidad y detener el notebook antes de lanzar el agente si está agotada.
- Los registros y nombres existentes se conservan. La comprobación previa no
  reserva capacidad: el límite concurrente sigue aplicándose al reservar en S3.
- La conexión debe hacerse antes de crear clientes/actores con esa sesión;
  los clientes ya creados conservan su copia anterior de los eventos boto3.
- `BudgetExceeded` está disponible desde `agentic_wallet`, sin submódulos.

La publicación se valida con pytest sobre el wheel instalado. Los informes de
presupuesto son snapshots inmutables con campos estables para exportación.

## 1.2.2

- El presupuesto conserva y valida el ámbito del Wallet al crear, consultar y
  reservar. S3Store directo sigue siendo una interfaz de bajo nivel: el llamador
  es responsable de su ámbito; para comprobación automática debe pasar un Wallet.
- La instrumentación asíncrona hace las operaciones de identidad e inicio/cierre
  fuera del event loop. Al cancelar se espera la operación S3 ya iniciada antes
  de propagar la cancelación. No se cancela un hilo de trabajo del SDK.
- Cancelar durante la escritura del inicio impide ejecutar negocio y registra
  un cierre cancelado. Cancelar durante el guardado de un resultado conserva
  ese resultado y no crea un segundo evento terminal. Una excepción de negocio
  se conserva aunque se solicite cancelación mientras se guarda su cierre.
- El histórico ordena instantes UTC con desempate estable por ID.
- Las consultas, exportaciones y proyecciones de actividad conservan False, 0,
  listas/diccionarios vacíos y cadenas vacías. Solo None permite fallback a text.
- Ocho pruebas de regresión cubren estos casos, la visualización de vacíos y
  las rutas de cancelación.

Los artefactos originales 1.2.1 del bundle se conservan separados. Esta versión
mantiene el SDK requerido agentic-systems==2.1.9 y el formato de registros S3.
