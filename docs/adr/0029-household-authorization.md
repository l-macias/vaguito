# ADR-0029 — Autorización inicial por hogar y sesión

Etapa 05.1, 17 de diciembre de 2026. Implementa los contratos de
[ADR-0028](0028-household-boundaries.md). La autorización efectiva de las
consolas y del almacenamiento se implementará en los bloques posteriores.

## Sujetos y ámbito

Una persona puede pertenecer a varios hogares. La pertenencia, la terminal
y la sesión tienen identificadores distintos. El ámbito personal pertenece
a la persona dentro de un hogar. Una clave se resolverá combinando ámbito y
clave, nunca por nombre de la persona. El ámbito compartido tiene hogar y
carece de dueño individual. El histórico carece de ambos y queda fuera de
esta política. La asignación histórica será un caso administrativo separado.

La terminal identifica una sesión actual. Cambiar el hablante exige rotarla.
Un invitado tiene sesión sin pertenencia y sin persona. Los intervalos de
vigencia son UTC, con inicio inclusivo y fin exclusivo. La terminal puede
ser compartida, aun cuando uno de los integrantes esté identificado.

## Política inicial

| Recurso | Integrante habilitado | Invitado |
|---|---|---|
| Personal | Solo su titular en canal privado. Lectura, edición, borrado, aprendizaje y salida | Denegado |
| Compartido | Solo lectura, salida o control publicados explícitamente para ese recurso en su hogar | Denegado |
| Histórico sin asignar | Denegado | Denegado |

Un invitado puede recibir ayuda general sin consultar recursos protegidos.
Por ahora se bloquea todo acceso personal desde un canal colectivo, incluso
la lectura previa a una respuesta. Es una decisión conservadora hasta contar
con canales privados verificables. No se creó una excepción de administrador.
El control de un recurso no habilita comandos arbitrarios ni su ejecución.

## Frontera de confianza

El servidor construye Binding a partir de una autenticación confiable. Un
objeto de Python o un par de UUID enviados por un cliente no son credenciales.
AccessReader deberá cargar metadatos autorizados en una instantánea
consistente sin acceder a texto ni valores privados. Authorization.check
comprueba la vinculación, la vigencia, la identidad y el recurso. Un recurso
ausente y uno ajeno devuelven el mismo error público.

Antes de confirmar una propuesta, emitir audio o despachar una operación,
recheck vuelve a leer el estado y rechaza cambios. CheckedAccess solo vive
en el servidor. No se serializa como permiso reutilizable. La revalidación
por sí sola no garantiza atomicidad frente a una revocación concurrente.
La persistencia deberá verificar versiones en la transacción de escritura,
y el despacho tendrá que validar la autorización en su propio límite.

## Pruebas y pendientes

Las pruebas usan un reloj controlado y un lector de metadatos simulado.
Cubren claves homónimas, hogares distintos, invitado, sesión vencida,
pertenencia inactiva, terminal revocada, cambio de identidad, cambio de
canal y permisos retirados. No se usa un proveedor ni una base doméstica.

Quedan fuera de 05.1 el registro persistente, la emisión de credenciales,
los filtros SQL por ámbito, el enlace con el motor de turnos y la auditoría.
La etapa 05 requiere además demostrar cero despachos y reservas ante una
denegación en las rutas reales. Mantener localhost hasta cerrar TD-002.
