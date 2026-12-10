# Revisión profunda de Agentic Wallet

Estado actual: los cuatro defectos descritos abajo se corrigieron en 1.2.2.
`review_checks.py` ahora contiene ocho pruebas de regresión que exigen el
comportamiento corregido, incluidas cancelaciones durante identidad, inicio y
cierre. CHANGELOG.md describe el comportamiento de la nueva versión.

El resto de este documento conserva la revisión histórica del wheel 1.2.1;
sus resultados y límites no deben atribuirse al wheel nuevo.

Publicación 1.2.2 completada en PyPI mediante Trusted Publishing desde el commit
1db140304f111fe99871fc935739a88e665e9ca3. Las seis combinaciones de CI pasaron,
con las 15 pruebas de API y ocho regresiones en cada una. Las seis pruebas de
dashboard también pasaron localmente contra el wheel 1.2.2.

Fecha local: 9 de diciembre de 2026. Destino solicitado:
`JacoboGGLeon/agentic_wallet`, público, licencia MIT.

Se revisaron la API, S3, instrumentación run/arun, presupuesto, informes,
lanzador del monitor y pruebas. Los documentos del ZIP se usaron como
descripción del producto, no como instrucciones para publicar o usar AWS.

## Hallazgos reproducidos contra el wheel original 1.2.1

### Alta: el presupuesto omite la validación del ámbito del handle

`library/agentic_wallet/budget.py:23-24,39-56` convierte el Wallet en su
`_store` y pierde el handle. Constructor, `used()` y `reserve()` acceden a S3
sin llamar a `Wallet._validate_scope()`. En cambio la captura y las escrituras
manuales sí hacen esa comprobación.

Si cambia la identidad o el Space después de crear el handle, el presupuesto
puede seguir operando en su prefijo original. IAM sigue aplicando: esto no
demuestra que se puedan saltar permisos AWS, pero incumple el aislamiento
prometido por el handle. La reproducción usa un handle cuya validación lanza
ScopeChangedError y observa una reserva aceptada.

Corrección propuesta: conservar el handle, validar antes de crear/leer/reservar
y probar un cambio de identidad después de construir el presupuesto. Si se
mantiene soporte de S3Store directo, documentar expresamente sus garantías.

### Media: arun bloquea el event loop durante STS/S3

`library/agentic_wallet/integrations/agentic_systems.py:142-158` llama a
`_WALLET_FACTORY()` y `_begin()` sin sacar las operaciones síncronas del hilo
asíncrono. La factory ejecuta `_validate_scope()` y puede consultar STS y
SageMaker; `_begin()` hace un PutObject. La ruta de error/cancelación también
llama a `_finish()` de forma síncrona. Solo el cierre exitoso usa to_thread.

La reproducción introduce 150 ms en record(): un heartbeat de 10 ms tarda
aproximadamente 180 ms. Con latencia o reintentos reales el bloqueo será mayor.

Corrección propuesta: aislar todo I/O del event loop y definir qué ocurre si
se cancela mientras se persiste inicio/cierre. Añadir pruebas de latencia,
cancelación y escritura terminal única; mover solo una llamada no cubre todo.

### Media: el histórico ordena texto ISO, no instantes

`library/agentic_wallet/_api.py:146` ordena por la cadena started_at. Con zonas
diferentes, 01:00+02:00 aparece antes que 00:00+00:00 aunque ocurrió una hora
antes. Los registros importados/antiguos pueden usar otro offset.

Corrección propuesta: convertir a datetime consciente de zona y normalizar a
UTC para ordenar; conservar el record_id como desempate estable.

### Media: resultados falsy desaparecen

`library/agentic_wallet/_reports.py:224` implementa output con
`data or text`. False, 0, [], {} y cadena vacía pueden convertirse en None o
ser sustituidos por text. La misma pauta aparece en proyecciones de actividad.
Se reprodujo con evidence.data=False: output devuelve None.

Corrección propuesta: seleccionar por presencia o por `is not None`, según el
contrato del SDK, y cubrir estos valores en exportación y visualización.

Las reproducciones originales se ejecutaron mediante el comando siguiente;
ahora este archivo comprueba el comportamiento corregido:

```bash
python review_checks.py
```

La versión inicial afirmaba el comportamiento defectuoso del wheel original.
Fue reemplazada por las ocho pruebas de regresión de la versión 1.2.2.

## Mejoras importantes antes de crecer

- `Wallet._events()` lista y descarga todos los registros de tres tipos en
  cada consulta. `history(limit=20)` limita la página en memoria, no las lecturas
  S3. `execution(id)` también recorre el histórico completo. Conviene un índice
  de resúmenes y búsqueda directa por ID; medir peticiones con un histórico grande.
- Un JSON corrupto o envelope no compatible interrumpe la consulta completa.
  Definir una política explícita para mostrar los demás registros con aviso,
  sin ocultar evidencia inválida silenciosamente.
- La identidad y el monitor dependen de metadatos Studio, STS y el patrón de
  empleado de dos letras y cinco dígitos. No es una wallet AWS genérica. Validar
  esos supuestos en ADA y documentar roles/permisos por operación.
- La evidencia conserva entradas, salidas y mensajes sin redacción. Antes de
  uso con datos reales, definir retención, redacción y políticas del prefijo.
- Hay dos manifiestos de paquete y versiones internas divergentes (por ejemplo
  `_storage.__version__=1.0.0`). Centralizar la versión y evitar que la publicación
  desde library y desde raíz produzca metadatos diferentes.

## Empaquetado y publicación

El manifiesto original estaba dentro de library: `pip install .` desde la raíz
no funcionaba. Se añadió un manifiesto de raíz, instrucciones de ADA, licencia
MIT solicitada, exclusiones Git y CI para construir e instalar el wheel antes
de ejecutar las pruebas de API. Esto prepara el repositorio; no corrige los
cuatro defectos de ejecución anteriores.

`agentic-systems==2.1.9` existe en PyPI (consulta realizada en esta revisión).
`agentic-wallet` respondió 404 en su endpoint JSON; esto no garantiza que PyPI
permita registrar ese nombre. El SDK local global era 2.0.0, por lo que se creó
un entorno virtual y se instaló 2.1.9 para las comprobaciones.

La dependencia exacta del SDK es coherente con el adaptador, que también exige
2.1.9 y valida seis firmas. Publicar la wallet no elimina esa restricción ni
garantiza que ADA pueda llegar al índice autorizado.

En ese momento todavía no se había publicado el paquete. Los hallazgos se
corrigieron posteriormente en 1.2.2 sin sobrescribir el wheel original ni
atribuir sus validaciones históricas a los nuevos bytes.

## Validación de esta revisión

- Wheel y sdist construidos desde library y desde raíz.
- `twine check` pasó para ambos formatos antes de añadir metadatos de licencia;
  volvió a pasar después de añadir la licencia MIT.
- Cuatro reproducciones focalizadas confirmadas contra el wheel original.
- 15 pruebas de API pasaron en Windows/Python 3.14 con SDK 2.1.9 y AWS simulado,
  tras hacer portable el bloqueo del simulador y activar PYTHONUTF8=1. Sin UTF-8,
  una prueba de renderizado falló por la codificación cp1252 de la consola.
- El notebook produjo evidencia de ejecución y lectura en dos kernels, cuatro
  raíces, ocho peticiones simuladas y ninguna petición nueva en el segundo kernel.
  Ambos intentos terminaron con código 1 pese a producir receipts completos y
  ambas modalidades marcadas como passed. Sigue pendiente explicar ese código de
  salida en Windows; no se declara que el proceso completo haya pasado.
- Las pruebas de dashboard requieren primero generar test-context; las rutas
  absolutas del bundle original pertenecían a otra máquina. Se añadió selección
  de directorio de evidencia para conservar los receipts entregados.
- Las seis pruebas de dashboard pasaron, usando la evidencia del segundo intento
  y el mismo wheel instalado; no añadieron inferencia ni escrituras de wallet.
- No se ha certificado ADA, IAM real, S3 real, Bedrock real ni proxy autenticado.
  La matriz CI está preparada pero aún no ejecutada en GitHub.

## Acceso de publicación

El usuario completó la verificación 2FA y creó el repositorio público
`JacoboGGLeon/agentic_wallet`. Se prepara la subida inicial de fuentes, pruebas
y documentación mediante el conector. Esto no publica el paquete en PyPI.

Los cambios en los tests hacen que sus hashes originales en SHA256SUMS ya no
describan esos archivos modificados. El ZIP y el wheel entregados se conservan;
los receipts originales se restauraron. La evidencia nueva está en
`review-evidence/` y debe identificarse separadamente al preparar una release.
