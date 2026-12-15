# ADR-0006: AI catalog administration

## Estado

En validacion.

## Contexto

El catalogo necesita operaciones administrativas
reutilizables desde diferentes interfaces.

La API HTTP todavia no dispone de autenticacion.

## Decision

- Implementar casos de uso administrativos independientes.
- Incorporar una CLI local mediante argparse.
- Centralizar la composicion de dependencias.
- Utilizar respuestas JSON.
- Registrar proveedores deshabilitados por defecto.
- Validar referencias de credenciales en la CLI.
- No mostrar secretos en los resultados.
- No exponer endpoints administrativos sin autenticacion.
- Configurar el timeout mediante Settings.

## Seguridad

La sincronizacion permite descubrir modelos, pero
no autoriza su ejecucion.

Las credenciales permanecen fuera de SQLite.

La CLI no permite habilitar inferencia.

## Consecuencias

La futura API administrativa reutilizara los mismos
casos de uso.

La CLI permanecera disponible para mantenimiento,
diagnostico y automatizaciones administrativas.

La autorizacion de inferencia requiere implementar
previamente la politica de costos y capacidades.
