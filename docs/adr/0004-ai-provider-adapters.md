# ADR-0004: AI provider adapters

## Estado

En validacion.

## Contexto

Vaguito requiere integrar proveedores de inteligencia
artificial con contratos, capacidades y mecanismos
de autenticacion diferentes.

El nucleo no debe depender directamente de sus SDK.

## Decision

- Contratos definidos mediante Protocol.
- Interfaces segregadas por capacidad.
- Registro explicito de adaptadores.
- Descubrimiento asincrono de modelos.
- Conservacion de identificadores externos.
- Normalizacion conservadora de capacidades.
- Timeouts configurables.
- Cierre explicito de recursos.
- Excepciones independientes del proveedor.

## Credenciales

Las entidades almacenan referencias, no secretos.

Las referencias de entorno deben utilizar el prefijo
VAGUITO*SECRET*.

El acceso arbitrario a otras variables de entorno
queda prohibido.

## Costos

El descubrimiento de modelos no autoriza inferencia.

Las capacidades tecnicas no demuestran gratuidad,
cuotas disponibles ni permisos de ejecucion.

La generacion de contenido requiere una politica
de autorizacion economica efectiva.

## Testing

Las pruebas automatizadas sustituyen los SDK externos
mediante mocks y no consumen cuotas reales.

Las comprobaciones reales se ejecutan expresamente
mediante herramientas de diagnostico.

## Consecuencias

Los nuevos proveedores pueden incorporarse mediante
adaptadores independientes.

Los contratos de generacion, voz y embeddings se
definiran segun sus responsabilidades especificas.

La sincronizacion persistente debera preservar
autorizaciones y configuraciones existentes.

La reutilizacion de clientes para operaciones
conversacionales tendra un ciclo de vida propio.
