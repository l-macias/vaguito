# Deuda tecnica y riesgos abiertos

## TD-001: Politica de costos de inteligencia artificial

Prioridad: critica.

AI_FREE_ONLY existe como configuracion, pero todavia
no tiene un mecanismo efectivo de cumplimiento.

No habilitar ejecucion automatica de modelos hasta
implementar la politica correspondiente.

## TD-002: Seguridad de acceso remoto

Prioridad: critica.

El servidor todavia no implementa autenticacion
ni autorizacion.

Mantener escucha exclusiva en localhost.

## TD-003: Readiness del esquema

Prioridad: alta.

El readiness comprueba conectividad, pero no verifica
que todas las migraciones esten aplicadas.

## TD-004: Configuracion dinamica

Prioridad: alta.

Los modelos pueden configurarse externamente,
pero falta el catalogo operativo y su administracion.

## TD-005: Fechas y portabilidad

Prioridad: media.

Validar el tratamiento de UTC y zonas horarias
entre SQLite y futuros motores de persistencia.

## TD-006: Rendimiento de las pruebas

Prioridad: media.

Las pruebas de catalogo aplican migraciones sobre
bases independientes.

Medir el tiempo de ejecucion conforme crezca
el conjunto de pruebas.

## TD-007: Documentacion general

Prioridad: media.

Completar README, arquitectura, roadmap,
documentacion de seguridad y changelog.

## Politica

Ningun pendiente debe eliminarse del registro
sin una implementacion y validacion verificables.
