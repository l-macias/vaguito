# Estado del proyecto

## Version objetivo

0.1.0 - Foundation

## Validado

- Workspace Python administrado por uv.
- Python 3.12.
- FastAPI y Application Factory.
- Configuracion centralizada.
- Logging estructurado.
- SQLAlchemy asincrono.
- Gestion de sesiones y transacciones.
- Health y readiness.
- Ruff y Pyright estricto.
- Repositorio GitHub.
- GitHub Actions sobre Linux.
- Migraciones Alembic.
- Catalogo ORM de proveedores y modelos.
- Integridad referencial y restricciones.
- Entidades y validaciones de dominio.
- Contratos de repositorios.
- Mappers entre ORM y dominio.
- Repositorios SQLAlchemy.
- Unit of Work.
- Normalizacion de fechas UTC.
- 63 pruebas automatizadas locales.
- Acceso experimental a Gemini Flash Lite.
- Generacion experimental de audio Gemini Live.

## En validacion

- Automatizacion del formato de migraciones.
- Contratos de descubrimiento de modelos.
- Registro de adaptadores.
- Resolucion de credenciales por referencia.
- Adaptador Gemini asincrono.
- Descubrimiento paginado de modelos.
- Normalizacion de metadatos.
- Clasificacion de errores externos.
- Gestion de timeouts y recursos.
- Pruebas de adaptadores mediante mocks.
- Diagnostico real de descubrimiento.
- Integracion continua del catalogo IA.

## Pendiente

### Foundation

- Integracion de secretos con el arranque.
- Persistencia de metadatos adicionales de modelos.
- Sincronizacion eficiente de catalogos por lotes.
- Preservacion de autorizaciones durante sincronizacion.
- Reordenamiento atomico de rutas.
- Contratos de generacion, voz y embeddings.
- Politica efectiva de costos y cuotas.
- Router multiproveedor.
- API de administracion del catalogo.
- Gestion centralizada de errores.
- Autenticacion administrativa.
- Validacion de migraciones en readiness.
- Documentacion tecnica general.

### Funcionalidades posteriores

- Motor conversacional.
- Memoria persistente.
- Streaming bidireccional de audio.
- Autenticacion y permisos de dispositivos.
- Agentes Windows.
- Integracion Android TV y Flow.
- Cliente Android compatible con API 23.
- Dashboard administrativo.
- Activacion local por voz.
- Vision y sensores.
- Automatizaciones domesticas.
- Observabilidad y mediciones de rendimiento.

## Restricciones permanentes

- Sin costos adicionales no autorizados.
- Sin modelos hardcodeados.
- Sin credenciales en el repositorio.
- Sin reduccion silenciosa del alcance.
- Sin considerar validada una funcion sin pruebas.
- Sin acceso remoto antes de implementar autenticacion.

## Actualizacion 2026-12-15

### Validaciones completadas

- 92 pruebas automatizadas aprobadas.
- Ruff y Pyright aprobados.
- Migracion correctiva 8e21c407bd62 aplicada.
- Correspondencia entre esquema ORM y SQLite validada.
- Provider Registry validado.
- Resolucion de credenciales validada.
- Adaptador Gemini asincrono validado.
- Descubrimiento real de 29 modelos mediante Gemini.
- Recuperacion de operaciones y limites de tokens.
- Deduplicacion y ordenamiento del catalogo.

### Hallazgos del descubrimiento real

- El catalogo contiene 27 modelos con generateContent.
- El catalogo contiene 2 modelos con embedContent.
- Gemini Live no aparece en el listado obtenido.
- Las operaciones declaradas no permiten inferir
  todas las capacidades de un modelo.
- La presencia en el catalogo no demuestra gratuidad.

### Siguiente incremento

- Persistencia completa de metadatos descubiertos.
- Registro automatico y manual de modelos.
- Trazabilidad temporal del catalogo.
- Sincronizacion transaccional por lotes.
- Preservacion de autorizaciones y rutas.
- Deteccion de cambios y modelos ausentes.
- Pruebas de idempotencia y concurrencia.

## Incremento 01.7: Sincronizacion del catalogo

Estado: en validacion.

### Implementado

- Revision numerica del catalogo por proveedor.
- Metadatos adicionales de modelos.
- Origen manual y automatico.
- Trazabilidad temporal.
- Contrato de sincronizacion.
- Repositorio especializado.
- Caso de uso CatalogSyncService.
- Comparacion de catalogos mediante diccionarios.
- Escrituras agrupadas y transaccionales.
- Preservacion de autorizaciones e identidades.
- Proteccion contra revisiones obsoletas.
- Deteccion de modelos ausentes y reapariciones.
- Pruebas unitarias y de integracion.
- Migracion 4bd827a63f19.

### Pendiente de validacion

- 107 pruebas automatizadas previstas.
- Reversibilidad de la nueva migracion.
- Correspondencia entre ORM y SQLite.
- Sincronizacion real de Gemini.
- Registro administrativo de proveedores.

## Incremento 01.8: Administracion del catalogo

### Validaciones anteriores

- Correccion de mappers de persistencia.
- Cuatro pruebas previamente fallidas aprobadas.
- 28 pruebas relacionadas aprobadas.
- Estrategia de testing selectivo incorporada.

### Implementado

- CatalogAdminService.
- Composition Root del modulo IA.
- Timeout de descubrimiento configurable.
- CLI administrativa local.
- Registro y listado de proveedores.
- Sincronizacion persistente de modelos.
- Consulta de modelos almacenados.
- Validacion de argumentos.
- Respuestas JSON.

### Pendiente de validacion

- 26 pruebas seleccionadas.
- Aplicacion de la migracion 4bd827a63f19.
- Registro real de Google Gemini.
- Primera sincronizacion persistente.
- Segunda sincronizacion e idempotencia.

## Cierre del incremento 01.8

Estado: validado localmente.

- 26 pruebas seleccionadas aprobadas.
- Migracion 4bd827a63f19 aplicada.
- Correspondencia del esquema ORM validada.
- CLI administrativa operativa.
- Proveedor Google Gemini registrado.
- 29 modelos almacenados en SQLite.
- Primera sincronizacion real exitosa.
- Segunda sincronizacion sin duplicados.
- Idempotencia verificada.
- Metadatos recuperables sin conexion externa.
- Proveedor y modelos deshabilitados para inferencia.
- Credenciales fuera de la base de datos.

Total acumulado: 126 pruebas automatizadas.

Pendiente ejecutar la suite completa mediante CI
antes del merge.

## Incremento 01.9A: Credential Management

Estado: en validacion.

- Archivo privado de secretos.
- Ubicacion configurable.
- Resolucion automatica de credenciales.
- Precedencia de variables de entorno.
- Interpolacion deshabilitada.
- Validacion centralizada de referencias.
- Integracion con Composition Root.
- Integracion con CLI y diagnosticos.
- Soporte de rotacion de credenciales.
- 15 pruebas nuevas de seguridad y composicion.
- 51 pruebas seleccionadas previstas.

Pendiente:

- Validacion local.
- Sincronizacion real sin introducir API key.
- Registro manual de modelos.
- Evidencias de capacidades.
- Autorizacion economica.
- Integracion del motor IA con lifespan.

## Cierre del incremento 01.9A

Estado: validado localmente.

- 51 pruebas seleccionadas aprobadas.
- 141 pruebas automatizadas acumuladas.
- Ruff y Pyright aprobados.
- Archivo privado de secretos protegido por gitignore.
- Resolucion automatica de credenciales validada.
- Sincronizacion real de Gemini exitosa.
- No se requiere introducir manualmente la API key.
- No se realizaron cambios en el esquema de datos.

Pendiente validacion integral mediante CI antes del merge.

## Cierre del incremento 01.9B

Estado: validado localmente.

- 66 pruebas seleccionadas aprobadas.
- 167 pruebas automatizadas acumuladas.
- Ruff y Pyright aprobados.
- Migracion 72c9e81b4a06 aplicada.
- Correspondencia entre ORM y SQLite validada.
- Administracion transaccional operativa.
- Control compartido de revisiones validado.
- Auditoria administrativa validada.
- Gemini 4 Live registrado manualmente.
- Preservacion de modelos manuales tras sincronizacion.
- 30 modelos registrados.
- 29 modelos descubiertos automaticamente.
- 1 modelo registrado manualmente.
- 0 modelos habilitados para inferencia.
- Esquemas de salida reutilizables implementados.

Pendiente validacion integral mediante CI antes del merge.
