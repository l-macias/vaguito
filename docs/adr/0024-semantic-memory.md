# ADR-0024 — Interpretación semántica opcional

Estado propuesto para revisión en feat/adaptive-memory.

## Decisión

El modo --semantic mantiene las reglas en español como primera opción.
Solo se ofrece interpretar una línea si las reglas no generan una propuesta,
un tema relacionado, una coincidencia directa ni un rechazo. Una clave
reconocida sin valor se informa localmente. Las expresiones rechazadas por
ambigüedad, privacidad o límites no se reenvían. El modo es excluyente con
--online, que permite conversación libre con historial.

El operador revisa la frase y escribe INTERPRETAR. El adaptador de memoria
invoca ConversationService.submit_isolated con un UUID de solicitud y una
consigna fija. La identidad de conversación se deriva del UUID de solicitud.
Se reclama la revisión vacía exacta para impedir la inclusión de historial.
Se reutilizan el propósito conversation, el estimador, la política económica,
el gateway, el ledger, el bloqueo de ejecución y las transiciones existentes.
El clasificador no recibe valores de memoria ni mensajes anteriores.
El mensaje del usuario sí puede contener datos personales.

## Contrato mínimo

Se requiere exclusivamente capacidad de texto. La respuesta debe ser una
línea de hasta 128 caracteres. No se habilita una capacidad de salida
estructurada por el solo hecho de solicitar un formato al modelo.

- NINGUNA finaliza sin consultar datos ni aplicar cambios.
- LEER seguido de una clave conocida sugiere un único tema.
- PROPONER seguido de una clave y un valor literal permite revisar un alta
  o corrección. Se limita a afirmaciones con señales de primera persona y
  fragmentos completos del original. Una pregunta no puede proponer escritura.

La salida sin validar no se imprime en la consola ni se interpreta como código.
No se admiten borrados, UUID, claves arbitrarias ni múltiples instrucciones.
Antes de consultar un tema sugerido por IA, la consola pide VER. Luego se
reutilizan la vista previa y la confirmación local de ADR-0023. Una respuesta
mal formada puede corresponder a una inferencia ya facturada en tokens.
No se reintenta ni se corrige contabilidad por un error del clasificador.

## Retención y límites

Cada interpretación es un turno durable independiente. El historial técnico
puede contener la frase y el texto original del modelo, aunque se cancele VER,
se rechace guardar el recuerdo o falle el análisis. No se garantiza borrado
retrospectivo. No ingresar secretos. Una interrupción tras crear la conversación
pero antes del reclamo puede dejar una conversación vacía. Ante un resultado
incierto revisar el UUID del turno, sin intentar un nuevo envío automático.

La validación sintáctica no prueba que la categoría elegida sea correcta.
El operador revisa la interpretación, especialmente ante menciones a terceros.
La precisión semántica en un proveedor real requiere evaluación por separado.

## Selección de la consigna

Un mensaje con «¿» o «?» usa una consigna de lectura. Se pide seleccionar
un campo útil para la respuesta aun si su valor se desconoce. El modelo
puede abstenerse. Los mensajes sin esos signos también admiten propuestas
de datos literales. La puntuación es una heurística y no detecta todas las
preguntas. Se mantiene la validación de salida y la autorización local.
La selección de consigna no agrega llamadas ni envía recuerdos.

## Preguntas sobre un dato olvidado

En preguntas terminadas en «?» el filtro admite introducciones de recuerdo
en primera persona como «me olvidé de cuál» y «no recuerdo mi». La excepción
solo cubre el prefijo inicial reconocido. Se mantienen los controles sobre
el resto del texto y el análisis local de privacidad del mensaje completo.
La autorización y la clasificación utilizan el original. No se asigna una
clave por el prefijo ni se habilitan escrituras o borrados por esta vía.
