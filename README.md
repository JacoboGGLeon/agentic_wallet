# Agentic Wallet

Biblioteca Python de captura y consulta de ejecuciones Agentic Systems en S3,
con identidad ADA/SageMaker Studio y monitor Streamlit opcional.

Repositorio: https://github.com/JacoboGGLeon/agentic_wallet

Nombre de distribución para PyPI: `agentic-wallet`. Import Python: `agentic_wallet`.
La versión 1.2.2 corrige los cuatro defectos de la revisión inicial; consulta CHANGELOG.md.

## Instalación local desde este repositorio

Python 3.11 o superior:

```bash
python -m pip install '.[monitor]'
```

Desde el repositorio publicado en GitHub:

```bash
python -m pip install 'agentic-wallet[monitor] @ git+https://github.com/JacoboGGLeon/agentic_wallet.git'
```

Para construir las distribuciones:

```bash
python -m pip install build twine
python -m build --outdir release-dist
python -m twine check release-dist/*
```

El `pyproject.toml` de la raíz permite instalar desde GitHub y construir el
paquete sin cambiar de directorio. La biblioteca permanece en
`Agentic_Systems_Wallet_1.4.2/library/agentic_wallet`.
La carpeta del bundle original es 1.4.2; la versión actual del paquete es 1.2.2.

## Instalación en ADA después de publicar en PyPI

En el kernel de destino:

```python
%pip install 'agentic-wallet[monitor]==1.2.2'
```

Reinicia el kernel después de instalar o actualizar. A continuación:

```python
import agentic_wallet
agentic_wallet.configure(s3='s3://TU_BUCKET/TU_PREFIJO/')
wallet = agentic_wallet.activate()
# Ejecuta tu Agent/System/Environment como de costumbre.
wallet.history()
```

Este comando de PyPI es el objetivo de publicación; el paquete aún no se ha
publicado desde este chat. ADA necesita acceso al índice autorizado que aloje
la wallet y `agentic-systems==2.1.9`, además de permisos STS/S3 y los metadatos
de Studio. Instalar el paquete no concede estos permisos.

Consulta la revisión en `REVIEW.md` y los pasos pendientes en `RELEASING.md`.
El repositorio público contiene la biblioteca y pruebas sintéticas de API.
El notebook original, los wheels y las evidencias históricas se conservan
localmente y no forman parte de esta subida pública.
