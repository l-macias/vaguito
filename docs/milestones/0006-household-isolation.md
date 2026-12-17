# Hito 0006 — Aislamiento doméstico en una terminal local

Etapa 05.5 · Prueba de integración sin red · Esquema `d71f39c284ae`

## Método

Se utilizan una base SQLite temporal migrada, identidades sintéticas, una
terminal lógica de canal privado y credenciales reales generadas en la prueba.
El reloj y el proveedor de texto son simulados. El motor de turnos, el control
de cuota y la conciliación usan los componentes del servidor. No se modifica
la base del operador ni se envía información a Gemini.

Desde la raíz del repositorio se reproduce con

```bash
uv run pytest -q apps/server/tests/integration/test_household_e2e.py
```

## Resultados observados en el entorno de desarrollo

| Escenario | Evidencia |
|---|---|
| Dos integrantes, invitado y regreso del primero | Los dos perfiles guardan nombre con versiones distintas. El selector recibe solo las claves del segundo y la respuesta usa su valor y su historial. Se conserva el dato histórico sin asignar. |
| Repetición, sesión anterior, historial ajeno, invitado y terminal revocada | Nueve solicitudes de chat rechazadas y auditadas. Ninguna preparación, llamada o reserva adicional por esos rechazos. Cuatro ejecuciones autorizadas y conciliadas en el escenario. |
| Revocación durante la selección | Solo se contabiliza la ejecución técnica ya iniciada. No se envía el valor privado ni se inicia la respuesta. |
| Cambio de integrante antes de guardar | La charla y revisión ya realizadas quedan conciliadas. La aprobación se bloquea sin crear recuerdo ni procedencia. |

Los tres casos de pytest pasaron. Las advertencias sobre Result.tuples()
corresponden a consultas existentes del módulo de IA. La integración en
main se verifica por separado en GitHub.

## Límites

El escenario comprueba el contenido preparado para el adaptador. No mide
la precisión de un modelo ni prueba el micrófono, Android, WiFi o biometría.
El operador selecciona la pertenencia. El invitado queda fuera del recorrido
privado. La prueba de revisión mantiene la propuesta dentro de una solicitud.
La revisión interactiva entre solicitudes continúa pendiente en TD-109.
La consola histórica permanece local. El emparejamiento corresponde a 06.
