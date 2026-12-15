# ADR-0003: AI domain and repositories

## Estado

Aceptada.

## Contexto

La logica de inteligencia artificial debe permanecer
independiente del motor de persistencia, los frameworks
web y los proveedores externos.

Los casos de uso necesitan coordinar operaciones sobre
proveedores, modelos y rutas dentro de una transaccion.

## Decision

- Entidades de dominio mediante dataclasses.
- Validacion de invariantes en el dominio.
- Enumeraciones para el vocabulario de capacidades.
- Protocols para contratos de repositorios.
- Implementaciones SQLAlchemy en infraestructura.
- Mappers explicitos entre ORM y dominio.
- Unit of Work para coordinar transacciones.
- Commit explicito desde la capa de aplicacion.
- Rollback de cambios pendientes al cerrar el contexto.
- Excepciones propias del dominio.

## Identidad

Los proveedores conservan su slug y adapter.

Los modelos conservan su proveedor e identificador
externo.

Las rutas conservan su finalidad y modelo asociado.

Los cambios operativos se realizan mediante nuevas
representaciones de las entidades.

La desactivacion se prefiere a la eliminacion fisica
para preservar referencias historicas.

## Configuracion

Los modelos reales, proveedores activos, prioridades
y preferencias no se definen en el codigo del dominio.

Las credenciales se almacenan fuera del catalogo.

## Fechas

La persistencia genera las fechas de creacion
y actualizacion.

Los mappers normalizan las fechas a UTC.

## Alternativas consideradas

- Utilizar directamente los modelos ORM.
- Repositorios CRUD genericos.
- Commit automatico en cada repositorio.
- Mapeo automatico de entidades.

## Consecuencias

La capa de dominio puede probarse sin SQLAlchemy
ni conexiones externas.

Los repositorios especializados reducen el acoplamiento,
pero requieren mantener mappers y contratos.

Las operaciones por lotes se implementaran junto con
los casos de uso de sincronizacion de catalogos.

Los cambios de prioridad que involucren varias rutas
deberan ejecutarse mediante una operacion atomica.

La capa de aplicacion es responsable de validar
permisos, costos, capacidades y autorizaciones antes
de habilitar el uso efectivo de modelos.
