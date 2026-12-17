# Vaguito en casa

Vaguito es un asistente doméstico compartido. Se lo puede llamar por su
nombre, conversar con él, pedirle una acción y darle tareas para más tarde.
Cada integrante decide qué puede recordar sobre él y qué comparte con el
resto de la casa. Un invitado puede recibir ayuda sin tener un perfil.

## Primera experiencia que queremos conseguir

Con la pantalla del HTC apagada, una persona dice «Vaguito, bajá un poco el
volumen de la PC del comedor». El teléfono detecta la activación localmente,
señala que está escuchando y recoge la orden completa. El servidor identifica
el destino, comprueba permisos, solicita un cambio acotado y verifica el
volumen resultante. Vaguito contesta por el parlante del celular y permite
un breve intercambio antes de volver al reposo.

Si hay dos equipos posibles, pregunta cuál. Si la PC está desconectada,
lo informa. Si pierde la conexión después de enviar la orden, evita repetir
el cambio hasta comprobar qué pasó.

## Cómo debe convivir con las personas

- En reposo escucha localmente la activación. La pantalla y la cámara quedan
  apagadas. El micrófono puede silenciarse y el estado debe ser perceptible.
- «Abrí los ojos» inicia una observación visible y acotada. «Cerrá los ojos»,
  el vencimiento o un fallo la terminan. Despertar la interfaz a distancia
  no concede acceso al micrófono, a la cámara ni al desbloqueo de Android.
- Los gustos pertenecen a una persona. La ubicación del televisor puede ser
  compartida. Los datos de una conversación privada no pasan a otra persona.
- Reconocer una cara o una voz ayuda a proponer quién está hablando.
  Ante dudas se usa el modo invitado. Se requiere consentimiento para
  registrar muestras personales y debe ser posible retirarlo.
- Una tarea explícita puede despertar al asistente para avisar una novedad.
  Una preferencia aprendida por sí sola nunca activa avisos ni acciones.
- La voz, el chat y un control remoto autorizado deben poder solicitar la
  misma acción bajo las mismas reglas.

## Ejemplo de iniciativa autorizada

«Avisame todos los días a las 18 si hubo novedades de mi club». Vaguito
resuelve el club del solicitante o lo pregunta, confirma la hora local y
el canal y guarda una tarea cancelable. Consulta fuentes fechadas, evita
repetir noticias y distingue falta de novedades de una consulta fallida.
«Eliminá la tarea del mercado de pases» afecta solo la tarea del solicitante.
Si hay varias coincidencias, pide elegir.

## Restricciones y límites

Usar los equipos disponibles, sin soldaduras, compras obligatorias ni API
pagas. Mantener proveedores intercambiables. Priorizar procesamiento local
para voces, rostros, contexto familiar y datos personales. Si no existe
una ruta permitida, degradar la función sin cambiar de destino a escondidas.

El teléfono requiere una prueba real de escucha, temperatura y autonomía.
El servidor central debe estar disponible para las funciones que dependen
de él. La precisión de identificación, el rendimiento de IA local y la
compatibilidad de Flow se determinarán con pruebas. No se propone grabar
continuamente la vida doméstica ni inferir emociones como hechos.

[Plan de ejecución](ROADMAP.md) · [Estado actual](PROJECT_STATUS.md)
