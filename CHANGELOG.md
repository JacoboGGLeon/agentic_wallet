# Cambios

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
