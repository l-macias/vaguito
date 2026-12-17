# ADR-0025 — Conversación natural y alcance de memoria

Propuesta para revisión en feat/adaptive-memory, sobre la entrega V6.

## Decisión para esta entrega

Mantener el chat local como herramienta de gestión y la clasificación
aislada de ADR-0024 como experimento. Para conversar, usar una sola
generación gobernada por turno con historial acotado, instrucciones
estables y datos aprobados por versión. El proveedor puede razonar sobre
varias preferencias a la vez. No hace falta clasificar la intención primero.

El operador selecciona hasta ocho claves de ADR-0022, incluso claves fuera
del vocabulario de ADR-0023. La consola muestra los valores y pide CHARLAR
una vez. El permiso cubre todos los valores mostrados en cada turno,
incluso si cambia el tema. Termina al salir del proceso o agotar el límite.
La autorización económica se evalúa por separado en cada ejecución.
La selección se valida por versión antes de reclamar el turno. Si cambió,
se interrumpe la sesión. Una lectura en curso conserva su instantánea.

El mensaje original se conserva en el historial aunque la entrada al proveedor
incluya datos adicionales. El texto generado puede repetir datos personales.
La sesión no puede ejecutar herramientas, crear avisos ni escribir en memoria.
El historial se conserva en SQLite. No se reanuda entre procesos sin
autorización. No hay reenvío automático después de un resultado incierto.

## Camino hacia memoria aprendida

1. Separar evidencia de recuerdos aceptados. Una sugerencia registrará el
   turno de origen, sujeto, alcance, fecha y estado de revisión. Distinguir
   hechos declarados, deseos temporales, bromas, citas y datos de terceros.
   Ninguna respuesta del asistente se tomará como evidencia del usuario.
2. Evaluar sugerencias con diálogos sintéticos y correcciones contradictorias.
   Empezar con revisión local. Una preferencia estable de bajo riesgo podrá
   promoverse automáticamente solo con una política habilitada por el usuario.
   Mantener versiones, procedencia, rectificación y protección contra la
   reaparición de información olvidada. Excluir secretos y decidir retención.
3. Seleccionar localmente un conjunto pertinente por destinatario, vigencia
   y presupuesto. La selección automática debe respetar el alcance concedido
   para cada proveedor. Comparar relevancia y filtraciones con casos inéditos.
4. Separar preferencias, suscripciones y acciones. Conocer el club de una
   persona no concede permiso para notificar. Un aviso deportivo requiere
   una fuente actual, horario con zona, verificación de cambios, ventana de
   silencio, deduplicación, canal autorizado y cancelación. Encender un
   televisor requiere una autorización distinta.

Los pasos de esta sección son diseño pendiente. No hay cambios de esquema,
tareas en segundo plano ni incorporación de proveedores en esta entrega.
