# Roadmap de Vaguito

El orden de trabajo se define aquí. El [estado actual](PROJECT_STATUS.md)
indica dónde retomar. Consultar la [visión](PROJECT_VISION.md) para decidir
si una propuesta aporta al producto y la [arquitectura](ARCHITECTURE.md)
para implementarla.

Una sola etapa activa. Cada fila describe un resultado verificable. Una
prueba de viabilidad puede adelantarse si aporta evidencia a la etapa actual.
No abre otra línea de desarrollo. Las ideas que no bloquean el objetivo se
anotan en [deuda técnica](TECHNICAL_DEBT.md) con la etapa de revisión.

## Base construida

| Etapa | Alcance alcanzado | Evidencia que se conserva |
|---|---|---|
| 01 | Servidor, catálogo, capacidades, cuotas, autorización y registro de consumo | [Primera ejecución](milestones/0001-first-real-ai-execution.md) |
| 02 | Historial acotado, turnos durables y recuperación | [Conversación real](milestones/0002-first-real-conversation.md) |
| 03 | Memoria explícita y conversación natural con perfil elegido | [Memoria persistente](milestones/0003-first-real-persistent-memory.md) y [charla natural](milestones/0004-first-natural-dialogue.md) |
| 04 | Aprendizaje revisado y selección contextual opcional | [Evidencia y límites](milestones/0005-reviewed-learning.md) |
| 05 | Hogar, sesiones y aislamiento por integrante | [Validación offline](milestones/0006-household-isolation.md) · PR #11 |

No reabrir estas etapas para pulir el tono. Los defectos que vulneren
privacidad, estabilidad, integridad o coste se corrigen al detectarlos.

## Camino al primer comando hablado

| Etapa | Entrega | Prueba de salida |
|---|---|---|
| 06 | Terminal Android y transporte local autenticado | El HTC se vincula y reconecta por WiFi, intercambia un evento y reproduce audio de prueba. Una terminal no vinculada queda bloqueada. Se registra una prueba con pantalla apagada. |
| 07 | Activación, escucha, transcripción, respuesta hablada y vuelta al reposo | Con pantalla apagada, «Vaguito» inicia un diálogo de dos turnos. Probar una orden sin pausa, interrupción, silencio, ruido de TV y corte de red. La cámara permanece apagada. |
| 08 | Ejecución local y degradación sin proveedor externo | Medir latencia, memoria y CPU en el equipo disponible. Demostrar una interacción local sin Internet y bloquear un destino externo prohibido. Documentar límites reales. |
| 09 | Herramientas tipadas, autorización y registro de efectos | Voz y texto producen la misma acción simulada. Probar denegación, confirmación, duplicado y resultado incierto sin ejecutar dos veces. |
| 10 | Agente Windows y adaptadores audiovisuales | Cambiar y verificar por voz el volumen de una PC real. Inventariar capacidades de TV y Flow. Demostrar una acción compatible o documentar el impedimento por dispositivo. |

**Hito doméstico.** Al terminar la 07 se puede hablar con la terminal. La
primera acción física verificable llega en la 10. Para esas pruebas se puede
usar una sesión vinculada manualmente. Identificar al hablante por voz llega
después.

## De equipos a rutinas

| Etapa | Entrega | Prueba de salida |
|---|---|---|
| 11 | Fuentes externas y datos actuales | Una consulta deportiva devuelve fuente, fecha de consulta y horario local, o explica por qué no se pudo verificar. Un fallo de red nunca se presenta como ausencia de noticias. |
| 12 | Tareas persistentes y avisos | Crear, listar, cambiar, pausar y eliminar una tarea por voz. Probar reinicio, silencio, novedad repetida, cambio de horario y cancelación antes del envío. |
| 13 | Identificación por voz con consentimiento | Evaluar dos integrantes, una visita, TV y audio reproducido. Ante ambigüedad mantener invitado. Verificar retiro del registro y que una voz sola no eleve permisos. |
| 14 | Cámara bajo demanda y reconocimiento voluntario | Abrir y cerrar por voz, comprobar indicador, vencimiento, desconexión y tratamiento de desconocidos. Verificar que no quedan imágenes por defecto. |
| 15 | Eventos ambientales, rutinas e iniciativa | Validar un sonido elegido y una rutina propuesta. Medir falsas alarmas, respetar silencios y comprobar que desactivar la rutina impide nuevos avisos. |
| 16 | Personalidad, ojos, expresividad y ajustes de experiencia | Evaluar conversaciones espontáneas, cambios de tema, interrupciones y despedidas con varios usuarios sin regresiones de privacidad ni control. |

## Etapa 06 · Orden de implementación

Rama `feat/android-terminal` desde main en `f6dc8fc`.
[Validación física completada](milestones/0010-terminal-validation.md). El inicio de 07 requiere el PR de 06 integrado en main.

1. Verificar herramientas de Windows, API y ABI del HTC por USB. Probar
   [el contrato de diagnóstico](adr/0034-terminal-probe.md) dentro del proceso.
2. Confirmar compilación compatible y definir la confianza inicial, el canal
   cifrado, la custodia de secretos y los límites de intentos. Probar rechazo
   de servidor y terminal no autorizados antes de abrir la LAN.
3. Instalar la app mínima por USB. Vincular una terminal de prueba, intercambiar
   el evento por WiFi, cortar la conexión y verificar reconexión sin duplicados.
4. Reproducir audio local de prueba y comprobar pantalla apagada, reposo,
   revocación y recuperación con el HTC real. Registrar evidencia y cerrar el PR.

La palabra de activación y la captura de voz corresponden a 07. La cámara
permanece desactivada. Mantener los datos históricos y las consolas fuera de la LAN.

## Etapa 07 · Orden propuesto tras integrar la 06

1. **[07.1 · Micrófono local](adr/0039-local-microphone.md).** Solicitar permiso al iniciar la prueba.
   Medir nivel de voz y silencio en el HTC con inicio y parada visibles,
   sin guardar ni transmitir audio. Verificar denegación, liberación y
   recuperación. Mantener disponible el control por scrcpy.
2. **07.2 · Activación.** Probar [actividad sonora local](adr/0040-adaptive-sound.md) y evaluar detección local de «Vaguito», consumo,
   falsas activaciones con TV y comportamiento con pantalla apagada.
   Medir reposo y recuperación sin depender de USB.
3. **07.3 · Conversación.** Integrar transcripción y respuesta hablada
   con la sesión y límites existentes. Probar interrupción, silencio,
   cortes de red y retorno al reposo. Verificar los dos turnos de la fila 07.

La identidad de invitado se conserva hasta contar con autorización explícita.
La identificación por voz pertenece a la etapa 13.
