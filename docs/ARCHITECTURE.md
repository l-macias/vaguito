# Arquitectura de Vaguito

[Visión](PROJECT_VISION.md) · [Orden de implementación](ROADMAP.md) · [Decisiones](adr/0028-household-boundaries.md)

## Qué existe al terminar la etapa 04

El servidor es un monolito modular Python 3.12 con FastAPI, configuración
externa, SQLAlchemy asíncrono, SQLite y migraciones Alembic. El router HTTP
de la copia revisada monta salud y disponibilidad. Las conversaciones se
operan por CLI. No hay una API doméstica autenticada disponible para el HTC.

| Área real en apps/server/src/vaguito | Responsabilidad actual |
|---|---|
| core e infrastructure | Configuración, ciclo de vida, base de datos y credenciales |
| modules/ai | Catálogo, evidencia de capacidad, rutas, estimación, política, reserva y conciliación |
| modules/conversation | Conversaciones, selección de contexto, turnos, exclusión y recuperación |
| modules/memory | Entradas versionadas, selección, revisión de propuestas y registro de origen |
| cli | Consolas locales y modos opcionales con proveedor |

Los modos automáticos son experimentales. La selección puede consumir una
generación adicional por mensaje y la revisión una generación adicional por
lote. Una clave puede revelar información por su propio nombre. El historial
puede repetir un dato después de quitarlo del perfil. Ver
[ADR-0026](adr/0026-reviewed-learning.md) y [ADR-0027](adr/0027-contextual-retrieval.md).

## Destino propuesto

La PC Windows aloja el servidor y decide qué se puede hacer. El HTC es la
primera terminal de voz y cámara. Otro Android puede incorporarse como
terminal independiente. La compatibilidad web del iPhone es opcional.
Kotlin, el transporte persistente y los motores de voz son candidatos que
deben pasar mediciones antes de convertirse en dependencias obligatorias.

```mermaid
flowchart TD
    A[Terminal Android] --> D[Ingreso autenticado]
    B[Chat o panel] --> D
    C[Planificador] --> D
    D --> E[Hogar, sesión y permisos]
    E --> F[Orquestación]
    F --> G[Memoria autorizada]
    F --> H[IA gobernada]
    F --> I[Acciones validadas]
    I --> J[Agente Windows]
    I --> K[TV o Flow compatible]
    I --> L[Fuentes de información]
    F --> M[Respuesta al canal permitido]
```

El diagrama describe el destino. No exige microservicios. Dominio mantiene
invariantes sin depender de transportes, ORM ni proveedores. Aplicación
orquesta casos de uso y puertos. Infraestructura adapta motores, dispositivos
y almacenamiento. CLI y API traducen entradas y salidas. Cada origen utiliza
la misma autorización, aunque una tarea programada no necesite un modelo.

## Recorrido de una orden

1. La terminal vinculada emite una solicitud identificable. El servidor
   valida credencial, caducidad, revocación y repetición. Resuelve hogar
   y sesión sin confiar en un nombre declarado por el cliente.
2. La sesión determina el actor y sus ámbitos. Una sesión ambigua usa
   invitado. La aplicación filtra el catálogo, los datos y el historial
   antes de cualquier selección. Revalida el permiso al usar la versión.
3. El motor interpreta intención y argumentos. Si necesita IA, pasa por
   capacidad verificada, ruta permitida para la clase de datos, estimación,
   control económico, reserva y conciliación. Lo desconocido se deniega.
4. Para una acción, se resuelve una capacidad publicada por un equipo
   autorizado. Se validan destino, argumentos, riesgo y confirmación.
   Una cadena libre producida por el modelo jamás se ejecuta como comando.
5. Se registra el identificador de la acción antes de enviar. El agente
   comprueba duplicados y devuelve evidencia. Un timeout tras el envío
   deja resultado incierto. Consultar el estado antes de repetir el efecto.
6. La respuesta distingue propuesta, envío y resultado comprobado. Solo
   se pronuncian datos permitidos para el canal y las personas presentes.

## Voz, cámara y disponibilidad

| Situación | Comportamiento objetivo |
|---|---|
| Reposo | Pantalla apagada, cámara inactiva, palabra de activación procesada localmente cuando el micrófono está habilitado |
| Escucha | Señal perceptible, captura acotada y cancelación explícita. Conservar el comienzo de órdenes pronunciadas sin pausa |
| Respuesta | Evitar que el parlante reactive al asistente. Aceptar interrupción y volver al reposo por inactividad |
| Cámara | Activación explícita con indicador visible, cierre local por orden, vencimiento o pérdida de sesión |
| Silencio | El control local de privacidad prevalece. Un despertar remoto no lo revoca |
| Red o servidor caído | Indicar indisponibilidad. Evitar acumular audio y órdenes para ejecución tardía |

El objetivo de reposo requiere pruebas en el HTC real. Registrar versión de
Android, distancia al micrófono, ruido, tiempo hasta la primera respuesta,
falsas activaciones, reconexiones, consumo y temperatura. Comparar silencio
con TV encendida y pantalla encendida con apagada. Medir CPU, RAM y latencia
en la PC antes de comprometer simultáneamente voz, visión e inferencia local.

## Datos y tareas

Priorizar procesamiento local. No enviar datos personales, voces, imágenes
ni conversaciones domésticas a servicios gratuitos que no permitan ese uso.
La política económica no sustituye la aptitud contractual ni el permiso
de privacidad. Mientras falte esa comprobación, probar integraciones externas
solo con datos sintéticos en un entorno y uso permitidos. No activar una
alternativa externa automáticamente si el motor local falla.

El planificador futuro tendrá propietario, zona horaria, condición, destino,
silencio, última ejecución y deduplicación. Volverá a validar permisos y
estado de la tarea antes de notificar. Un partido reprogramado invalida el
aviso anterior. El servidor conserva la tarea si la terminal duerme. Tras una
caída se evalúa la vigencia del aviso antes de emitirlo.

## Evolución del repositorio

Mantener los módulos actuales. El primer bloque de la 05 introduce límites
de hogar y acceso dentro del mismo servidor. No abrir servicios a la LAN
hasta disponer de autenticación y revocación verificadas. No versionar
direcciones locales, modelos fijos, muestras biométricas ni copias de bases.
