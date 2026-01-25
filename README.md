Social Network - Instrucciones de desarrollo

Este proyecto usa exclusivamente `uv` como gestor de paquetes/entorno. No se debe usar `pip` directamente.

Comandos básicos:

- Sincronizar dependencias: `uv sync`
- Ejecutar pruebas E2E: `uv run python3 scripts/e2e_tests.py`
- Ejecutar script de salud: `uv run python3 scripts/health_check.py`

Notas:
- El `uv.lock` contiene un lock de paquetes, pero la instalación y gestión de entornos se hace únicamente con `uv`.
- Evita ejecutar `pip install` o `pip3 install` en este workspace; usa `uv` para reproducibilidad.

