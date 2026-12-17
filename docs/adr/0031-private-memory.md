# ADR-0031 — Perfil privado y selección de recuerdos

Etapa 05.3a · 17 de diciembre de 2026. Amplía [ADR-0030](0030-household-storage.md).

## Acceso al perfil

El servidor obtiene la identidad mediante IdentitySource. La implementación
de pruebas simula una sesión. La implementación de terminales llegará en 05.4.
PrivateProfile.open vincula terminal, sesión y pertenencia con la decisión de
Authorization. El identificador de pertenencia identifica el perfil. El hogar
y el dueño se derivan de la identidad y se verifican contra SQLite. Una
pertenencia inactiva impide el acceso incluso si la sesión indica lo contrario.

Para uso privado se construye SQLAlchemyMemoryRepository con profile. En cada
operación comprueba el permiso antes y después del acceso, dentro de la misma
transacción. Las escrituras privadas adquieren primero el bloqueo de escritura
SQLite mediante BEGIN IMMEDIATE. Si falla la segunda comprobación se deshacen.
Los filtros SQL de 05.2 siguen separando las claves, versiones y páginas.
Un cambio de identidad o de sesión exige abrir un perfil nuevo.

## Selección

El catálogo y SelectiveTurns consultan la autorización del mismo servicio de
memoria. El selector verifica las entradas aprobadas y revisa el acceso antes
y después de la consulta técnica, antes de la charla y antes de entregar la
respuesta. La comprobación también se aplica al catálogo vacío. Un ámbito
personal o compartido configurado manualmente para almacenamiento no permite
usar el selector. La consola histórica continúa reservada al operador local.

## Evidencia y límites

Las pruebas usan SQLite, el motor de turnos y el registro económico reales
con un proveedor simulado. Antes de seleccionar, una denegación no prepara
solicitudes ni reserva cuota. Tras seleccionar, una revocación impide la
segunda solicitud. Después de generar, se preserva la conciliación y se
retiene la respuesta si el permiso se perdió.

Las comprobaciones del selector dejan una ventana hasta el despacho interno.
Falta vincular conversación, turnos técnicos, aprendizaje y recuperación al
perfil, comprobar el permiso dentro del motor y descartar candidatos al rotar
la sesión. No conectar perfiles privados a la consola histórica, HTTP ni voz
hasta integrar esas rutas. Mantener el historial anterior sin asignación.
