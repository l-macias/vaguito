# ADR-0002: AI Provider Catalog

## Estado

Aceptada.

## Contexto

Vaguito debe integrar distintos proveedores de
inteligencia artificial sin depender de identificadores
de modelos definidos en el código fuente.

Los proveedores pueden incorporar, modificar o retirar
modelos y alterar sus cuotas, capacidades y precios.

## Decisión

Separar la configuración en tres entidades:

- AIProvider: configuración del proveedor.
- AIModel: catálogo de modelos por proveedor.
- AIRoute: selección de modelos por finalidad.

Las rutas admiten prioridades independientes para
permitir estrategias de respaldo.

Los proveedores, modelos y rutas estarán deshabilitados
por defecto hasta su activación explícita.

La disponibilidad de un modelo no implica autorización
para utilizarlo.

## Credenciales

Las credenciales permanecerán fuera del catálogo.

Los proveedores almacenarán referencias a credenciales,
nunca claves de API en texto plano.

## Política de costos

La disponibilidad técnica y la elegibilidad económica
son conceptos independientes.

El descubrimiento de un modelo no implica que sea
gratuito ni que esté autorizado para ejecutar solicitudes.

Los modelos con condiciones económicas desconocidas
no deberán ejecutarse bajo una política exclusivamente
gratuita.

## Integridad

- Identificadores UUID.
- Claves foráneas obligatorias.
- Identificadores de modelos únicos por proveedor.
- Prioridades únicas por finalidad.
- Prioridades no negativas.
- Migraciones administradas por Alembic.

## Alternativas consideradas

- Identificadores de modelos hardcodeados.
- Configuración exclusiva mediante variables de entorno.
- Tablas independientes por proveedor.

## Consecuencias

La arquitectura permite administrar proveedores y
modelos dinámicamente sin modificar el núcleo.

Los adaptadores serán responsables de traducir las
particularidades de cada API a contratos comunes.

La selección de modelos deberá contemplar capacidades,
disponibilidad, autorización, cuotas y costos.

El cumplimiento de estas políticas será implementado
y validado antes de habilitar la ejecución automática.
