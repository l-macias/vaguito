# ADR-0014: Token Estimation and Request Limits

## Estado

En validacion.

## Contexto

Las operaciones de inferencia requieren estimar
su consumo antes de realizar reservas economicas.

Los modelos pueden utilizar tokenizaciones
diferentes y contabilizar categorias adicionales
de tokens.

El consumo exacto no siempre puede determinarse
localmente antes de la ejecucion.

Las solicitudes excesivas tambien pueden afectar
la disponibilidad de recursos locales.

## Decision

- Implementar RequestLimits.
- Validar cantidad de mensajes.
- Validar tamanos mediante bytes UTF-8.
- Limitar instrucciones del sistema.
- Limitar contenido acumulado.
- Limitar presupuesto solicitado de salida.
- Utilizar una heuristica local conservadora.
- Contemplar overhead de solicitudes y mensajes.
- Incorporar margen de seguridad configurable.
- Reservar tokens adicionales de salida.
- Utilizar aritmetica entera con redondeo superior.
- Definir perfiles por proveedor, adaptador y modelo.
- Priorizar perfiles especificos.
- Permitir perfiles generales explicitamente configurados.
- Rechazar destinos sin perfil.
- Exponer un desglose de estimacion.
- Reutilizar el contrato TokenEstimator existente.
- Configurar limites mediante Pydantic Settings.
- Incorporar un Composition Root configurado.

## Seguridad economica

La estimacion local no constituye una garantia
absoluta de consumo maximo.

El gobierno economico conserva la autoridad
sobre las reservas y el despacho.

Los resultados reales deben conciliarse mediante
metadatos fiables del proveedor.

Un exceso de consumo mantiene el comportamiento
de bloqueo preventivo existente.

La existencia de un perfil no autoriza
economicamente una operacion.

## Limitaciones

La heuristica no implementa tokenizadores
especificos de modelos.

Los perfiles iniciales no estan calibrados
mediante consumos reales.

La reserva adicional de salida no controla
por si misma el razonamiento del proveedor.

El adaptador real debe aplicar restricciones
compatibles con el presupuesto reservado.

Los limites de dominio no sustituyen
los limites de transporte HTTP.

Los perfiles se administran mediante
configuracion local, sin auditoria persistente.

## Consecuencias

Los futuros adaptadores deben utilizar
el estimador configurado.

No se realizan llamadas externas para contar tokens.

No se requieren nuevas dependencias.

No se requieren migraciones.

La inferencia externa permanece deshabilitada.

## Validacion

Decision aceptada.

Pruebas unitarias, de configuracion e
integracion aprobadas localmente.

Estimacion y limites integrados con el
gateway de ejecucion autorizada.

La heuristica permanece pendiente de
calibracion mediante consumos reales.

No se habilita inferencia externa hasta
completar las restricciones del adaptador
y verificar la autorizacion economica.

Pendiente validacion integral mediante CI.
