# Hito 0003 — Primera respuesta real con memoria explícita

El 16 de diciembre de 2026, Vaguito respondió correctamente en una conversación
nueva a una pregunta sobre tres datos guardados en la memoria local. El turno
se ejecutó en Windows desde Git Bash con la ruta conversation, el proveedor
google-primary y el modelo models/gemini-3.5-flash-lite.

## Qué se comprobó

El script seleccionó por UUID las versiones vigentes de nombre, color_favorito
y nombre_asistente. También verificó que la clave descartable color_prueba
estuviera ausente. La conversación arrancó vacía, sin una instrucción de
sistema que aportara esos datos. La pregunta no incluía las respuestas.

La CLI incorporó los tres valores al contexto del mensaje enviado al proveedor.
La respuesta identificó correctamente los tres. La lectura posterior verificó
dos mensajes, la pregunta original intacta y la respuesta asociada al turno.
Se omiten los valores personales y el texto de la respuesta en este documento.

| Registro | Resultado |
| --- | --- |
| Conversación | `61fe14af-9a3f-5505-a630-5f72e496c160` |
| Turno y ejecución | `fd70b381-54cf-5d87-b315-329349bd7c56` |
| Estado del turno | `completed` |
| Conciliación | `finalized_known` |
| Solicitudes locales disponibles antes del envío | 2 |
| Fin previsto del permiso temporal | 2026-12-16 23:57:22 UTC |
| Política original | Restaurada y comprobada al finalizar |

El registro no aporta el saldo posterior, los tokens exactos ni la latencia.
Para inspeccionar la ejecución sin repetirla, usar desde la raíz del proyecto

```bash
uv run python -m vaguito.cli.conversation status fd70b381-54cf-5d87-b315-329349bd7c56
```

## Alcance

Se validó la reutilización de datos locales seleccionados explícitamente en
un turno sin historial previo. La selección asistida, la extracción automática
y la memoria multiusuario siguen pendientes. Ver [ADR-0022](../adr/0022-explicit-memory.md)
y [TD-095 y TD-096](../TECHNICAL_DEBT.md).
