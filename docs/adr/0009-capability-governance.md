# ADR-0009: Capability governance

## Estado

En validacion.

## Contexto

El catalogo externo declara operaciones y posibles
capacidades, pero esas declaraciones no garantizan
la funcionalidad efectiva de un modelo.

Vaguito necesita evaluar capacidades mediante
evidencias independientes y trazables.

## Decision

- Almacenar evidencias en una tabla independiente.
- Mantener historial de observaciones y revocaciones.
- Distinguir observaciones manuales y pruebas tecnicas.
- Registrar procedencia, observacion y vencimiento.
- Utilizar fechas con zona horaria.
- Evaluar vigencia en el momento de la consulta.
- Seleccionar la ultima decision por revision.
- No recuperar permisos anteriores automaticamente.
- Conservar metadatos historicos como catalog_hints.
- No considerar catalog_hints como evidencias verificadas.
- Incrementar la revision del proveedor en cada escritura.
- Confirmar evidencia y auditoria atomicamente.
- Exponer contratos de salida explicitamente tipados.
- Separar los comandos de capacidades de la CLI principal.

## Estados

- unverified
- attested
- verified
- expired
- revoked

Una observacion administrativa no equivale a una
verificacion tecnica automatizada.

## Seguridad

No existe un comando publico para registrar resultados
tecnicos como si hubieran sido ejecutados.

El repositorio interno admite este tipo de evidencia
para permitir la futura integracion de verificadores.

No se ejecutaran pruebas externas que consuman
recursos hasta disponer de autorizacion economica.

Las evidencias no modifican automaticamente la
disponibilidad ni la autorizacion de los modelos.

La referencia de una evidencia no debe contener
secretos ni datos privados de conversaciones.

## Rendimiento

La evaluacion recupera las ultimas revisiones por
capacidad, utilizando un indice compuesto.

El historial completo se consulta independientemente
mediante resultados acotados.

## Consecuencias

La seleccion futura de modelos debera utilizar
evidencias efectivas y no solamente los metadatos
del catalogo.

El reporte actual es informativo y no constituye
una autorizacion atomica de inferencia.

La ejecucion de pruebas tecnicas, sus autorizaciones,
artefactos y procedencia verificable se implementaran
en incrementos posteriores.

El downgrade elimina la tabla de evidencias y
requiere un respaldo si contiene registros.

## Validacion

Decision aceptada.

Pruebas unitarias y de integracion seleccionadas
aprobadas.

Migracion y correspondencia ORM validadas.

Reportes reales de capacidades operativos.

Las verificaciones tecnicas externas permanecen
pendientes de autorizacion economica.
