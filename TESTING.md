# Pruebas con pytest

Ejecuta estos comandos en un checkout del repositorio de GitHub. El extra
`test` instala dependencias de prueba; no copia la suite al directorio de trabajo.
El bundle ADA es de ejecución. La suite y sus fixtures están en el repositorio.

Construir e instalar el wheel (no usar imports desde las fuentes):

```bash
python -m pip install build
python -m build --outdir release-dist
python -m pip install 'release-dist/agentic_wallet-1.3.0-py3-none-any.whl[monitor,test]'
python -m playwright install chromium
python -m pytest
```

En Linux, Playwright puede necesitar `python -m playwright install --with-deps chromium`.
La instalación del navegador es un paso explícito; si falta, el test falla,
no se omite silenciosamente. `BROWSER_EXECUTABLE` permite indicar un Chromium
de prueba instalado en otra ruta.

## Comprobaciones separadas

```bash
# API, presupuestos, contratos, CLI y regresiones
python -m pytest -m 'not integration' --cov=agentic_wallet --cov-report=term-missing

# Notebook, seis casos AppTest y navegador real con HTTP/WebSocket
python -m pytest -m integration
```

Los drivers heredados de UI modifican boto3 y levantan servidores. Su import
durante la colección está bloqueado por conftest; pytest los ejecuta mediante
test_integration.py en procesos independientes con fixtures recién generadas.
Esto no excluye su validación: la suite de integración exige que los seis casos
del dashboard y el driver del navegador terminen correctamente.

El notebook se ejecuta en dos kernels desde una carpeta vacía, bloqueando
imports de notebook_support. La segunda ejecución debe añadir cero peticiones
al modelo y cero escrituras S3. AWS está simulado con credenciales ficticias;
el proxy es solo loopback y no certifica la autenticación de ADA.

## Cobertura e informes

La cobertura de unidades se guarda con pytest-cov. Los procesos de integración
guardan datos adicionales en test-results/subprocess-coverage. Para combinarlos:

```bash
python -m pytest --cov=agentic_wallet --cov-report=xml:test-results/coverage.xml --junitxml=test-results/all.xml
python -m coverage combine --append --keep test-results/subprocess-coverage
python -m coverage report -m
python -m coverage xml -o test-results/coverage.xml
```

No se afirma cobertura del 100%. El reporte identifica las líneas pendientes,
incluidas rutas de error y diferencias de plataforma. CI ejecuta unidades en
Linux/Windows con Python 3.11, 3.12 y 3.14, y la integración completa en Linux.
La publicación depende de ambos jobs y promueve los artefactos ya comprobados.
