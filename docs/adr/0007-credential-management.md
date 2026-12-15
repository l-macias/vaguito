# ADR-0007: Credential management

## Estado

En validacion.

## Contexto

Vaguito necesita resolver automaticamente credenciales
de proveedores sin almacenarlas en el codigo ni
en la base de datos.

El sistema debe admitir diferentes configuraciones
de despliegue sin modificar los adaptadores.

## Decision

- Separar configuracion general y secretos.
- Utilizar referencias de credenciales en SQLite.
- Priorizar variables de entorno del proceso.
- Admitir un archivo privado configurable.
- Deshabilitar interpolacion de variables.
- Validar el prefijo VAGUITO*SECRET*.
- Rechazar credenciales vacias.
- Sanitizar errores de lectura.
- No modificar globalmente os.environ.
- Resolver credenciales cuando sean necesarias.
- Inyectar el resolvedor desde Composition Root.

## Seguridad

El archivo de secretos debe permanecer fuera de Git.

El archivo de ejemplo no debe contener valores reales.

El archivo local no proporciona cifrado en reposo.

Los permisos de acceso al sistema de archivos
deben proteger las credenciales.

Los adaptadores no deben registrar secretos.

## Consecuencias

La CLI puede ejecutarse sin introducir credenciales
manualmente.

La rotacion de secretos no requiere modificar
el catalogo de proveedores.

Las operaciones de alta frecuencia requeriran
un ciclo de vida apropiado de clientes y secretos.

La configuracion experimental anterior se conserva
hasta completar su migracion definitiva.

Una futura implementacion de CredentialResolver
podra utilizar un gestor de secretos del sistema
operativo sin modificar los adaptadores.

## Validacion

Decision aceptada.

Pruebas automatizadas seleccionadas aprobadas.
Sincronizacion real sin intervencion manual validada.
Proteccion del archivo privado en Git comprobada.
