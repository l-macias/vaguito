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

El catalogo dispone de persistencia y contratos.

Falta implementar sus casos de uso, administracion,
seleccion dinamica y sincronizacion con proveedores.

## TD-005: Fechas y portabilidad

Prioridad: media.

Los mappers normalizan las fechas a UTC.

Validar el comportamiento completo de fechas,
precisiones y zonas horarias al incorporar otros
motores de persistencia.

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

## TD-008: Sincronizacion eficiente de catalogos

Prioridad: alta.

Los repositorios implementan operaciones individuales.

Antes de habilitar sincronizaciones completas,
implementar operaciones por lotes y medir su rendimiento.

Preservar los modelos existentes, las autorizaciones
del usuario y las referencias de enrutamiento.

## TD-009: Reordenamiento de rutas

Prioridad: alta.

Las prioridades son unicas dentro de cada finalidad.

Implementar una operacion transaccional de
reordenamiento que evite conflictos temporales
de unicidad.

## TD-010: Portabilidad de restricciones SQL

Prioridad: media.

La convencion actual de nombres de restricciones
unicas utiliza la primera columna.

Las restricciones compuestas que comparten esa columna
pueden generar nombres repetidos.

Revisar y corregir mediante migracion versionada
antes de certificar compatibilidad con PostgreSQL.

## TD-011: Gestion segura de configuraciones

Prioridad: alta.

El diccionario de configuracion de proveedores
valida su compatibilidad con JSON.

Falta incorporar esquemas por adaptador, restricciones
de campos, limites de tamano y resolucion de secretos.

No almacenar claves API dentro de este diccionario.

## TD-012: Concurrencia y consultas administrativas

Prioridad: media.

Evaluar control de actualizaciones concurrentes,
paginacion y limites de resultados al implementar
la API administrativa.

## Politica

Ningun pendiente debe eliminarse del registro
sin una implementacion y validacion verificables.
