# ADR-0030 — Identidades y propiedad de recuerdos en SQLite

Etapa 05.2 · 17 de diciembre de 2026. Complementa [ADR-0029](0029-household-authorization.md).

## Decisión

La revisión `b649e1af308d` parte de `81d4b76c02fa`. Cada vínculo entre
hogar y persona tiene un UUID y un estado activo. El alta interna crea las
identidades faltantes y el vínculo en una transacción. Repetir el alta
produce conflicto sin reactivar pertenencias.

El UUID de versión, ya único, pasa a ser la clave primaria de memory_entries.
Cada modificación sigue generando una versión nueva. Tres índices únicos
parciales evitan los duplicados que SQLite admitiría con columnas nulas.

| Hogar | Persona | Unicidad |
|---|---|---|
| Ausente | Ausente | Clave histórica |
| Presente | Ausente | Hogar y clave compartida |
| Presente | Presente | Hogar, persona y clave personal |

Una restricción impide propietario sin hogar. Las claves foráneas comprueban
la existencia del hogar y, para datos personales, la pertenencia conjunta.
La pertenencia puede quedar inactiva sin perder el dato. La autorización
debe comprobar su vigencia por separado.

El repositorio recibe un ámbito interno y filtra en SQL antes de paginar,
buscar o modificar. La consola de operador y el aprendizaje anterior siguen
limitados al histórico. No hay asignación automática ni búsqueda alternativa
en otro ámbito. Compartir un ámbito de almacenamiento no concede permisos.

## Ensayo y recuperación

Con los procesos detenidos, verificar la revisión de origen y hacer una
copia con sqlite3.backup. Verificar integrity_check, ensayar primero en
otra copia y comprobar alembic check, foreign_key_check, versiones, fechas,
valores, turnos y orígenes. Mantener el respaldo fuera de Git. Nunca ejecutar
el código de la etapa 04 contra el esquema nuevo, porque desconoce los filtros.

La prueba test_preserve_history_and_restore usa una base sintética de la 04.
Verifica ida, vuelta y segunda subida. Si existen identidades o recuerdos
asignados, la reversión se detiene antes de eliminar tablas. Restaurar una
copia anterior descartaría cambios posteriores. Preservar también el estado
actual y planificar la recuperación antes de reemplazar una base real.

## Límites

El ámbito lo elige código interno de confianza. Quedan pendientes el enlace
a la sesión, la validación de permisos por recurso, los orígenes e historiales
por actor y la asignación administrativa revisada. No habilitar tráfico
multiusuario ni aceptar un ámbito proporcionado por un cliente.
