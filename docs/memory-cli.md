# Usar memoria entre conversaciones

Desde la raíz en Git Bash. El módulo está pensado para una sola persona
por base local. No guardes credenciales, claves de API ni información sensible.

## Validar antes de migrar

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q apps/server/tests/unit/test_memory.py \
  apps/server/tests/integration/test_memory_integration.py \
  apps/server/tests/integration/test_conversation_turns_integration.py \
  apps/server/tests/integration/test_migrations.py
uv run alembic heads
uv run alembic current
git diff --check
git status --short
```

El código debe mostrar 5b91ce703af2 y la base anterior 78d251e46bf0.
La prueba test_explicit_memory_across_conversations verifica los datos que
efectivamente llegan al adaptador local en dos conversaciones independientes.
Los tests usan SQLite temporal y funcionan sin activar Gemini.

## Aplicar después de validar y respaldar

Con los procesos detenidos y un backup SQLite reciente verificado,
confirmá la ruta y la revisión antes de aplicar en destino. La migración
agrega únicamente memory_entries. Un downgrade elimina todos los recuerdos.

```bash
uv run alembic upgrade 5b91ce703af2
uv run alembic current
uv run alembic check
```

## Probar localmente

Estos comandos requieren la migración. No hacen inferencia. El ejemplo
usa un dato ficticio. Las claves admiten hasta 48 caracteres ASCII, empiezan
por una letra minúscula y continúan con minúsculas, números o guion bajo.
Los valores se leen de una línea de entrada estándar de hasta 512 bytes UTF-8.
Para datos personales ejecutá add o update sin el printf y escribí el valor
cuando se solicite, así queda fuera del historial de comandos.

```bash
export PYTHONUTF8=1
uv run python -m vaguito.cli.memory list
printf 'turquesa\n' | uv run python -m vaguito.cli.memory add color_demo
```

Copiá el campo version en VERSION. La lista muestra claves, versiones y fecha.
Usá --after con la última clave para avanzar. El límite admite 1 a 100 filas.

```bash
VERSION="reemplazar-por-uuid"
uv run python -m vaguito.cli.memory show "$VERSION"
uv run python -m vaguito.cli.memory preview "$VERSION"
printf 'violeta\n' | uv run python -m vaguito.cli.memory update "$VERSION"
```

La actualización devuelve otra versión. Usá ese UUID para las operaciones
siguientes. Una versión anterior no se puede enviar, corregir ni borrar.

```bash
NUEVA="reemplazar-por-uuid-nuevo"
uv run python -m vaguito.cli.memory preview "$NUEVA"
```

## Seleccionar datos para un turno

Solo con autorización de envío real, proveedor habilitado, política gratuita
para inferencia, cuota disponible y evidencia vigente. La opción --memory
puede repetirse hasta ocho veces con versiones distintas. El proveedor
recibirá esos datos. La vista previa permite revisar el prefijo, sin validar
el presupuesto final ni enviar la solicitud.

```bash
uv run python -m vaguito.cli.conversation create
CONVERSACION="reemplazar-por-uuid-de-conversacion"
TURNO=$(uv run python -c 'import uuid; print(uuid.uuid4())')
uv run python -m vaguito.cli.conversation send "$CONVERSACION" --turn "$TURNO" --memory "$NUEVA"
```

Preguntá por el color de demostración. Repetí la selección solo cuando
quieras adjuntar el dato en un nuevo turno. Ante una interrupción, consultá
status con el UUID original y pending. No reenvíes una ejecución incierta.
La CLI de memoria no modifica permisos, rutas ni cuotas.

## Olvidar

```bash
uv run python -m vaguito.cli.memory forget "$NUEVA"
uv run python -m vaguito.cli.memory list
```

El borrado descarta la versión del almacén local para selecciones posteriores.
Puede quedar información en mensajes y respuestas, solicitudes en curso,
copias de seguridad o registros externos. La prueba de ausencia debe usar
una conversación nueva para evitar que el historial incluya la respuesta previa.
