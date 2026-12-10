# Publicación pendiente

1. Resolver los hallazgos prioritarios de REVIEW.md y añadir sus regresiones.
2. Destino solicitado: `JacoboGGLeon/agentic_wallet`, público, MIT. Se añadió
   LICENSE y metadata MIT al manifiesto raíz. El repositorio público ya existe.
3. Confirmar disponibilidad del nombre en la cuenta PyPI. La consulta JSON de
   agentic-wallet respondió 404 durante esta revisión; esto no reserva el nombre.
4. Si se modifica la biblioteca, seleccionar una nueva versión y sincronizar
   ambos pyproject.toml, __init__.py y documentación. No sobrescribir versiones
   ya publicadas. Los artefactos originales del bundle se conservan separados.
5. Ejecutar CI contra wheels instalados. La matriz preparada incluye Linux y
   Windows con Python 3.11, 3.12 y 3.14; aún no se ha ejecutado en GitHub.
6. Validar notebook, monitor y permisos reales en un Space ADA con una prueba
   determinista, sin inferencia. Verificar que la lectura no escribe registros.
7. Configurar un Trusted Publisher en PyPI con el propietario, repositorio,
   workflow y environment exactos; usar un environment protegido `pypi` y un job
   con `id-token: write`. Publicar con pypa/gh-action-pypi-publish después de que
   pase la validación. No se ha añadido un disparador que publique automáticamente.
8. Probar en un kernel ADA limpio `%pip install 'agentic-wallet[monitor]==VERSION'`
   desde su índice autorizado y comprobar la versión con importlib.metadata.

GitHub: https://github.com/JacoboGGLeon/agentic_wallet (público, MIT).
PyPI: nombre de distribución `agentic-wallet`; import Python `agentic_wallet`.
El acceso GitHub está disponible mediante el conector tras completar la verificación
manual. No se han solicitado ni leído tokens PyPI. Publicar el repositorio no
publica automáticamente el paquete en PyPI.

Referencia: https://docs.pypi.org/trusted-publishers/using-a-publisher/
