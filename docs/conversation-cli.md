# Conversación por texto en Git Bash

## Validación aislada

Desde la raíz del repo, después de extraer el ZIP con el árbol limpio.

```bash
uv sync --locked --all-packages
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q apps/server/tests/{unit,integration}/test_conversation*.py \
  apps/server/tests/unit/test_reservation_recovery.py \
  apps/server/tests/integration/test_reservation_recovery_repository.py \
  apps/server/tests/integration/test_migrations.py
git diff --check
git status --short
```

La prueba test_cli_two_turns usa un adaptador local con router, fallback
y ledger. test_process_lock_and_cli_recovery comprueba dos procesos.
La suite completa queda para CI antes del merge.

## Instalación

Comprobá la base con `uv run alembic current` y el código con
`uv run alembic heads`. La migración 78d251e46bf0 sobre 2f8c6d4e91a3
solo crea conversation_turn_resolutions. Para aplicar en la base real,
primero acordá la actualización, detené todos los procesos antiguos y
hacé un backup consistente de SQLite (incluido el WAL si corresponde).
Una vez autorizado, ejecutá `uv run alembic upgrade head` y verificá
`uv run alembic current`. El downgrade borra la auditoría.

## Uso

```bash
uv run python -m vaguito.cli.conversation create
uv run python -m vaguito.cli.conversation history "$CONVERSACION" --limit 20
uv run python -m vaguito.cli.conversation pending --limit 20
uv run python -m vaguito.cli.conversation status "$TURNO"
```

Asigná a CONVERSACION el UUID devuelto por create y a TURNO el UUID del
turno que querés consultar. history admite --before con una secuencia
exclusiva. Las listas aceptan de 1 a 100 filas. Solo history y el resultado
de send muestran contenido. No compartas sus salidas si contienen datos privados.

### Envío con autorización

send puede consumir cuota. Usalo solo con autorización expresa, perfil
habilitado, evidencia vigente, política gratuita y cuota acotada.
Para un mensaje nuevo, generá una sola vez el UUID y conservalo.

```bash
TURNO=$(uv run python -c 'import uuid; print(uuid.uuid4())')
uv run python -m vaguito.cli.conversation send "$CONVERSACION" --turn "$TURNO"
```

Escribí una línea y pulsá Enter. Sin --turn la CLI genera e imprime
el UUID por stderr antes del envío. Si se interrumpe, consultá status
y pending. No repitas el mensaje con otro UUID. Un rechazo previo puede
dejar el mensaje guardado y el turno failed.

## Cierre sin respuesta

Detené todos los ejecutores, incluidos los anteriores a esta actualización.
Usá status y revisá el campo ledger y el proveedor antes de decidir.

| ledger | Acción |
| --- | --- |
| absent | Confirmar inactividad aunque falte la reserva. |
| reserved | Conciliar primero la reserva sin despacho. |
| dispatched | Conciliar primero el consumo incierto. Puede bloquear el grupo. |
| cancelled | Cerrar sin respuesta tras comprobar la cancelación. |
| finalized_known | Aceptar la pérdida del texto. Se conserva el consumo. |
| finalized_unknown | Aceptar la pérdida sin modificar el bloqueo económico. |
| inconsistent | Investigar la discrepancia sin forzar el cierre. |

Para reserved o dispatched consultá primero la reserva con el mismo UUID.
La segunda orden modifica el ledger y solo corresponde tras verificar
la inactividad y aceptar el efecto económico de ADR-0012.

```bash
uv run python -m vaguito.cli.recovery show --provider "$PROVEEDOR" --reservation "$TURNO"
uv run python -m vaguito.cli.recovery recover --provider "$PROVEEDOR" \
  --reservation "$TURNO" --minimum-age-seconds 300 \
  --reference "interrupcion local verificada" --confirm-offline
uv run python -m vaguito.cli.conversation status "$TURNO"
```

Para cerrar, asigná EVIDENCIA al valor exacto de ledger recién verificado.
Se esperan 300 segundos desde la última actividad, incluida la conciliación,
con mínimo configurable de 60. El cierre conserva el mensaje y deja el turno
failed. No se puede recuperar el texto perdido. Si changed es false, revisá
el estado terminal existente.

```bash
uv run python -m vaguito.cli.conversation resolve "$TURNO" \
  --expected "$EVIDENCIA" --confirm-offline
```

Si hay conflicto de bloqueo, revisá los procesos y la ruta local de SQLite.
No borres archivos .turn-lock. Ver ADR-0021.
