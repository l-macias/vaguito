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

No reabrir estas etapas para pulir el tono. Los defectos que vulneren
privacidad, estabilidad, integridad o coste se corrigen al detectarlos.

## Camino al primer comando hablado

| Etapa | Entrega | Prueba de salida |
|---|---|---|
| 05 | Hogar, integrantes, invitado, dispositivos, sesiones y permisos | Dos personas usan la misma clave sin filtraciones. Un invitado, una terminal revocada y una petición sin permiso quedan fuera de los datos privados. Los datos antiguos se conservan sin asignación implícita. |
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

## Etapa 05 · Secuencia y cierre

Rama `feat/household-foundation`. Ver [evidencia de 05.5](milestones/0006-household-isolation.md).
Antes de iniciar la 06, comprobar CI e integración del PR de hogar en main.

1. Modelar hogar, persona, pertenencia y visitante. Definir ámbito personal,
   compartido y anterior sin propietario. Probar la matriz del
   [ADR-0028](adr/0028-household-boundaries.md) con casos permitidos y denegados.
2. Persistir identidades y propiedad. Ensayar en una copia con datos de la
   04. Resolver claves homónimas, conservar versiones, turnos y procedencia.
   Verificar reversión antes de tocar datos reales.
3. Propagar el contexto de acceso por memoria, conversación, selección,
   aprendizaje y recuperación. Probar aislamiento antes de consultar IA.
4. Registrar terminales y sesiones revocables. Definir cómo se autentica
   una petición local, cómo caduca y cómo se audita una denegación.
5. Ejecutar el escenario completo con dos usuarios y un invitado, sin red
   externa. Cerrar el PR y registrar la evidencia antes de abrir la 06.

Fuera de esta etapa quedan una app Android completa, biometría, modelos
nuevos, automatizaciones, noticias, estética y ajuste de personalidad.
