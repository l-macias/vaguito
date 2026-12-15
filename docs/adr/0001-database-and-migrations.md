# ADR-0001: Database and migrations

## Estado

Aceptada.

## Contexto

Vaguito requiere persistencia local, reproducible y
compatible con una arquitectura modular.

El sistema debe funcionar sin contratar infraestructura
externa ni depender de una base de datos remota.

## Decisión

- SQLite como motor inicial.
- SQLAlchemy con sesiones asíncronas.
- Alembic como gestor exclusivo de migraciones.
- UUID como identificadores de entidades.
- Claves foráneas habilitadas explícitamente.
- Transacciones gestionadas por los casos de uso.
- Una sesión por unidad de trabajo.
- Pruebas sobre bases de datos aisladas.
- Configuración de conexión mediante Settings.

## Alternativas consideradas

- PostgreSQL como motor inicial.
- Acceso directo mediante sqlite3.
- Generación automática de tablas durante el arranque.

## Consecuencias

SQLite simplifica el despliegue local, pero limita
la concurrencia de escrituras.

Una futura migración a PostgreSQL requerirá validar
tipos, restricciones, fechas y comportamiento
transaccional.

Las migraciones deben revisarse antes de aplicarse.

Los cambios destructivos requieren una estrategia
de respaldo y recuperación.
