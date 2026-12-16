# 02.8C + 02.8D — Integración de contexto y orquestación de turnos

## Alcance

- Integra la ventana de contexto de 02.8C.1 con la validación de solicitudes
  de IA existente. Se toma el mínimo entre los límites de conversación y
  los límites de solicitud del estimador. El router estima el request exacto
  para cada modelo candidato y el gateway realiza la reserva económica.
- La instrucción de sistema y el último mensaje de usuario no se truncan.
  Se incluyen solamente pares históricos completos y contiguos dentro
  de los límites de contexto. Si no hay modelo elegible, no se llama a la API.
- Se utiliza el propósito de ruta `conversation`, sin IDs de modelos
  hardcodeados ni cambios de política económica.
- Se reclama un turno único y se guarda el mensaje de usuario en una
  transacción; el UUID del turno es el UUID de la ejecución de IA.
- No se mantiene una transacción de base de datos abierta durante la inferencia.
- La respuesta se persiste en otra transacción solamente si el ledger
  correspondiente está finalizado, en modo inference/generate_content,
  con consumo conocido y coincidente.
- No se reintenta una ejecución incierta ni se generan UUID alternativos.
- `pending` bloquea otra mutación de la conversación; `failed` conserva
  el mensaje de usuario y permite un nuevo turno con otro UUID; `completed`
  vincula ambos mensajes.
- Un rechazo comprobado antes de reservar/despachar puede marcar el turno
  como fallido. Una cancelación, timeout incierto, respuesta no finalizada
  satisfactoriamente o fallo de persistencia conserva el turno pendiente.

## Configuración opcional

Estos valores son defaults internos. No hace falta editar .env.
Se pueden ajustar en la configuración local sin incluir credenciales.

```dotenv
VAGUITO_CONVERSATION_MAX_MESSAGES=21
VAGUITO_CONVERSATION_MAX_MESSAGE_BYTES=8192
VAGUITO_CONVERSATION_MAX_SYSTEM_INSTRUCTION_BYTES=4096
VAGUITO_CONVERSATION_MAX_TOTAL_CONTENT_BYTES=32768
VAGUITO_CONVERSATION_MAX_OUTPUT_TOKENS=512
```

Los límites de bytes no equivalen a tokens. No se relajan los límites
del estimador, modelo, cuota o política para que una solicitud entre.
Si el contexto seleccionado no cabe en ningún candidato, no se hace
un segundo intento automático con menos contexto.

## Migración

`2f8c6d4e91a3` sobre `9a3c8d2e71b4`, crea `conversation_turns`
e índice único parcial de un turno pendiente por conversación.
No transforma mensajes antiguos ni modifica el ledger.

Antes de aplicar en la base real: detener el servidor, realizar una copia
consistente de la base (incluidos los archivos SQLite WAL/SHM si existen,
o utilizar el backup de SQLite) y confirmar la revisión actual. Validar
primero mediante la suite de integración que usa una base aislada.

## Validación local

En la raíz del repo, Git Bash:

```bash
FILES=()
while IFS= read -r f; do
  [[ "$f" == *.py ]] && FILES+=("$f")
done < <(git ls-files -m -o --exclude-standard)

uv run ruff check --select I --fix "${FILES[@]}"
uv run ruff format "${FILES[@]}"
uv run ruff check "${FILES[@]}"
uv run pyright

uv run pytest apps/server/tests/unit/test_conversation_turns.py \
  apps/server/tests/unit/test_conversation_turn_service.py \
  apps/server/tests/unit/test_conversation_turn_settings.py \
  apps/server/tests/unit/test_conversation_context_window.py \
  apps/server/tests/integration/test_conversation_turns_integration.py \
  apps/server/tests/integration/test_conversation_repository_integration.py \
  apps/server/tests/integration/test_conversation_persistence_integration.py
```

No se realizan llamadas a proveedores en las pruebas nuevas: se utiliza un
adaptador local y el router/fallback/ledger existentes en las integraciones.

Tras aprobar y respaldar la base:

```bash
uv run alembic current
uv run alembic upgrade head
uv run alembic current
git diff --check
git status --short
```

La revisión esperada tras el upgrade es `2f8c6d4e91a3`.

## Pendientes explícitos

- Recuperación administrativa segura de turnos pendientes, con conciliación
  del ledger y sin redispatch. Hasta entonces, un turno incierto permanece
  bloqueado deliberadamente.
- Exposición de conversación mediante CLI/API y prueba real autorizada.
- Selección adaptativa de contexto por presupuesto específico de cada
  candidato; en este bloque la estimación y la autorización se delegan
  al router existente sobre un contexto fijo.

La migración inversa elimina los registros de turnos y sus vínculos:
no ejecutar downgrade sobre conversaciones reales sin un respaldo.
