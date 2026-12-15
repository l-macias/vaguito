# ADR-0005: AI catalog synchronization

## Estado

En validacion.

## Contexto

El descubrimiento externo debe actualizar el catalogo
persistente sin perder autorizaciones, identidades
ni referencias de enrutamiento.

## Decision

- Persistir operaciones y limites de tokens.
- Registrar origen manual o automatico.
- Registrar primera y ultima deteccion.
- Separar deteccion de verificacion efectiva.
- Recuperar el catalogo externo antes de escribir.
- Consultar los modelos existentes en conjunto.
- Comparar identificadores mediante diccionarios.
- Agrupar escrituras en una transaccion.
- Utilizar revisiones para concurrencia optimista.
- Rechazar resultados vacios o duplicados.
- Preservar autorizaciones y referencias.
- Conservar registros manuales ausentes.
- No eliminar fisicamente modelos retirados.

## Concurrencia

Cada sincronizacion obtiene una revision inicial.

La escritura requiere actualizar atomicamente esa
revision.

Si otra sincronizacion confirmo cambios, el resultado
anterior debe rechazarse.

Tambien se comprueba la configuracion actual del
proveedor antes de persistir el resultado.

## Seguridad

El descubrimiento no autoriza inferencia.

Los modelos nuevos permanecen deshabilitados.

Las condiciones economicas requieren una politica
independiente.

## Consecuencias

El catalogo puede sincronizarse repetidamente sin
duplicar modelos ni perder identidades.

Las fechas de ultima deteccion cambian incluso
cuando los metadatos permanecen iguales.

Las capacidades conservadas deben evaluarse antes
de autorizar su utilizacion efectiva.

Los cambios administrativos concurrentes requeriran
coordinacion adicional al implementar sus endpoints.

Las pruebas de concurrencia bajo carga real quedan
pendientes de la etapa de rendimiento.
