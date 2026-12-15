# ADR-0011: Inference Gateway

## Estado

En validacion.

## Contexto

Vaguito necesita un punto centralizado para
coordinar las operaciones de inteligencia artificial.

Los adaptadores externos no deben ser utilizados
directamente por los motores conversacionales,
herramientas o clientes.

Las operaciones deben participar en los mecanismos
de gobierno tecnico y economico existentes.

## Decision

- Definir contratos tipados de generacion de texto.
- Separar descubrimiento y ejecucion de proveedores.
- Incorporar un registro independiente de ejecucion.
- Resolver destinos desde el catalogo persistente.
- Separar instrucciones del sistema y mensajes.
- Exigir estimacion previa de consumo.
- Validar limites de entrada y salida.
- Exigir capacidades verificadas para inferencia.
- Separar pruebas tecnicas de inferencia normal.
- Reservar cuota antes del despacho.
- Revalidar el destino y sus capacidades.
- Despachar mediante autorizacion economica.
- Conciliar el consumo antes de devolver resultados.
- No ejecutar reintentos automaticos.
- Sanitizar errores de proveedores externos.
- Inyectar adaptadores y estimadores explicitamente.

## Seguridad

La inferencia normal requiere autorizacion
administrativa y disponibilidad del modelo.

Las pruebas tecnicas utilizan permisos economicos
independientes para evitar dependencias circulares.

Las operaciones de prueba no constituyen una
interfaz publica de generacion arbitraria.

Los fallos posteriores al despacho se concilian
con consumo desconocido cuando no existe
informacion fiable.

## Limitaciones

La revalidacion tecnica y el despacho economico
todavia no forman una autorizacion atomica.

Un fallo abrupto del proceso puede dejar
reservas pendientes de conciliacion.

La cancelacion repetida puede interrumpir
las operaciones de recuperacion.

Los adaptadores y estimadores actuales de prueba
no representan verificaciones reales de proveedores.

No existe todavia un adaptador externo de ejecucion
habilitado por el Composition Root.

## Consecuencias

El motor conversacional reutilizara el gateway.

Los adaptadores no seleccionaran modelos ni
administraran cuotas por su cuenta.

El gateway no implementara logica de personalidad,
memoria o seleccion dinamica de modelos.

Antes de habilitar ejecucion externa deben
completarse la recuperacion de reservas,
la estimacion conservadora de tokens y la
autorizacion integral previa al despacho.

## Validacion

Decision aceptada.

Pruebas unitarias y de integracion seleccionadas
aprobadas localmente.

Integracion con Economic Governance validada
mediante repositorios persistentes.

Validaciones defensivas compatibles con
el analisis estatico estricto.

El gateway permanece sin adaptadores externos
habilitados hasta completar los requisitos
de recuperacion y autorizacion integral.
