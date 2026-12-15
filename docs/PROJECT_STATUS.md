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
