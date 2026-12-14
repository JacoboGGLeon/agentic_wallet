# Publicación de agentic-wallet 1.3.0

Publicada y verificada: https://pypi.org/project/agentic-wallet/1.3.0/

Workflow: https://github.com/JacoboGGLeon/agentic_wallet/actions/runs/49417964090

La matriz de seis combinaciones, la integración y la publicación pasaron.
Se verificaron hashes e instalación limpia desde PyPI. Los 67 casos unitarios
también pasaron contra esa instalación. El informe RELEASE-1.3.0.json registra
los artefactos, commit y alcance de las verificaciones. No volver a publicar 1.3.0.

La suite completa local pasó 70 casos de pytest, con 90 % de cobertura combinada.
Para futuras versiones, ejecutar la CI reutilizable completa: 67 casos por
combinación Linux/Windows y Python 3.11/3.12/3.14, más las tres integraciones
en Linux. Promover únicamente los artefactos construidos en ese mismo workflow.

## Historial: publicación 1.2.2

El procedimiento que sigue documenta la publicación histórica de 1.2.2.

Publicada: https://pypi.org/project/agentic-wallet/1.2.2/

Ejecución de publicación:
https://github.com/JacoboGGLeon/agentic_wallet/actions/runs/48484889121

Las seis combinaciones de la matriz y el job publish terminaron correctamente.
El procedimiento siguiente se conserva como referencia para futuras versiones;
no se debe volver a publicar 1.2.2.

GitHub: https://github.com/JacoboGGLeon/agentic_wallet (público, MIT).
Distribución PyPI: `agentic-wallet`. Import Python: `agentic_wallet`.

Los cuatro defectos de 1.2.1 están corregidos en 1.2.2. Los manifiestos raíz y
library y el __version__ público están sincronizados. Los artefactos originales
del bundle no se sustituyen ni se publican como si fueran esta nueva versión.

## Configuración de PyPI

Iniciar sesión en PyPI y configurar un Pending Trusted Publisher si el proyecto
aún no existe (https://pypi.org/manage/account/publishing/):

| Campo | Valor |
|---|---|
| PyPI project name | agentic-wallet |
| Owner | JacoboGGLeon |
| Repository | agentic_wallet |
| Workflow | publish.yml |
| Environment | pypi |

La configuración concede a ese workflow permiso para publicar este paquete.
No requiere compartir contraseñas o tokens con el agente. Un Pending Publisher
no reserva el nombre: la creación efectiva ocurre con la primera publicación.

## Promoción de artefactos

Ejecutar manualmente `Publish agentic-wallet to PyPI` en main con version=1.2.2.
El workflow llama primero a la matriz CI completa (Linux/Windows, Python
3.11/3.12/3.14). Cada job construye wheel/sdist, valida metadata, instala el wheel
y ejecuta las 15 pruebas de API y las ocho regresiones.

Solo si todos los jobs pasan, el job publish descarga las distribuciones del
job Linux/Python 3.11 de esa misma ejecución y verifica nombre, versión y conjunto
exacto de archivos. Luego usa OIDC y pypa/gh-action-pypi-publish. La publicación
se serializa y no se activa al hacer push. No omitir releases existentes ni
sobrescribir versiones: ante un conflicto, inspeccionar primero el estado PyPI.

## Verificación posterior

Verificar que PyPI publica exactamente 1.2.2, comparar los SHA-256 con los
artefactos del workflow e instalar desde PyPI en un entorno limpio. En ADA:

```python
%pip install 'agentic-wallet[monitor]==1.2.2'
```

Reiniciar el kernel; comprobar importlib.metadata.version('agentic-wallet').
Validar el acceso real STS/S3 y el proxy desde ADA. Las pruebas simuladas no
certifican las políticas de ese entorno ni su acceso al índice autorizado.

Referencias:
https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/
https://docs.pypi.org/trusted-publishers/using-a-publisher/
