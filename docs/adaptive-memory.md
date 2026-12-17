# Chat con memoria asistida

## Inicio local

Desde la raíz del repositorio con la base en 5b91ce703af2.

```bash
uv run python -X utf8 -m vaguito.cli.chat
```

Si Git Bash en Windows no reconoce la terminal interactiva, usá esta variante
con el entorno virtual ya sincronizado.

```bash
winpty .venv/Scripts/python.exe -X utf8 -m vaguito.cli.chat
```

El modo local sirve para conversar sobre los recuerdos admitidos y
administrarlos sin proveedor. La consola muestra los valores en pantalla.
Escribí una frase por vez y esperá cada pregunta. Respondé **s**, **sí** o **si**
para confirmar una modificación. Enter o cualquier otra respuesta la cancela.
No pegues bloques de líneas que incluyan confirmaciones.

| Tema | Ejemplo de alta o cambio | Ejemplo de consulta |
| --- | --- | --- |
| nombre | Me llamo Ana | ¿Cómo me llamo? |
| nombre_asistente | Te llamás Vaguito | ¿Cómo te llamás? |
| color_favorito | Ahora mi color favorito es azul | ¿Cuál es mi color favorito? |
| comida_favorita | Mi comida favorita es la pizza | ¿Qué cocino? |
| ciudad | Vivo en Rosario | ¿Dónde vivo? |
| idioma | Prefiero hablar en español | ¿Qué idioma prefiero? |
| mascota | Mi mascota se llama Luna | ¿Cómo se llama mi mascota? |

Para comida y color se reconocen las variantes de favorito, preferido y predilecto.
También podés escribir «Recordá que vivo en Rosario» o «Cambiá mi color
favorito a verde». Las reglas aceptan combinaciones simples de temas.
Si una misma frase propone dos valores para una clave, reformulá por
separado. Los valores libres y las claves personalizadas siguen disponibles
en la [CLI explícita](memory-cli.md).

## Prueba con los recuerdos del hito 0003

1. Preguntá «¿Cómo me llamo, cuál es mi color favorito y cómo te llamás vos?».
2. Probá «Ahora mi color favorito es violeta». Respondé **no**.
3. Volvé a preguntar por el color. El original debe seguir disponible.
4. Si comida_favorita está libre, decí «Mi comida favorita es la pizza» y confirmá.
5. Escribí /salir y abrí la consola de nuevo. Probá «¿Qué cocino?».
6. Decí «Olvidá que mi comida favorita es pizza» y confirmá. Consultá otra vez.

El olvido elimina el registro local. No purga conversaciones previas,
respaldos ni información enviada a terceros. /nuevo separa el historial
de la sesión y mantiene el almacén local. /ayuda muestra ejemplos.

## Modo con proveedor

Únicamente tras verificar permisos de inferencia, evidencia vigente, perfil,
ruta y cuota. La consola no modifica la política de pruebas técnicas.

```bash
uv run python -X utf8 -m vaguito.cli.chat --online
```

La consola muestra qué valores adjuntaría y si existe historial reciente.
Solo **ENVIAR** autoriza ese turno. Los mensajes y el historial seleccionado
pueden llegar al proveedor. Si no querés compartir el historial usá /nuevo
antes de la pregunta. Las modificaciones reconocidas se mantienen locales.
Una consulta genérica puede no activar ningún recuerdo. No escribas secretos.
Al interrumpirse una operación, consultá pending y status según la
[guía de turnos](conversation-cli.md). No repitas un envío incierto.

## Verificación selectiva

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q apps/server/tests/unit/test_adaptive_memory.py \
  apps/server/tests/unit/test_memory.py \
  apps/server/tests/integration/test_memory_integration.py \
  apps/server/tests/integration/test_conversation_turns_integration.py
git diff --check
git status --short
```

La suite completa queda para CI antes de integrar.

## Interpretación de frases nuevas

Con la configuración habitual, el chat sigue funcionando localmente.
Para evaluar el modo híbrido, verificá antes la evidencia de texto, el
perfil, la ruta, la política gratuita de inferencia y la cuota disponible.
El comando no activa Gemini ni cambia permisos. Una política que solo
autoriza probes no permite interpretar mensajes.

```bash
uv run python -X utf8 -m vaguito.cli.chat --semantic
```

1. Probá «¿Qué cocino?». Es una regla local. Si existe comida_favorita
   mostrará su valor sin solicitar inferencia.
2. Probá «¿Qué plato elegiría siempre?». Si la consola ofrece interpretarla,
   revisá el texto. Enter cancela. INTERPRETAR autoriza un turno externo
   aislado. Se guardan la frase y la respuesta técnica en SQLite.
3. Si el modelo sugiere el tema correcto, escribí VER para leer el dato
   localmente. El valor guardado no se adjunta al clasificador.
4. Para ensayar una propuesta, usá «Si me das a elegir, prefiero las
   empanadas». Si se interpreta correctamente, revisá el valor anterior
   y el propuesto. Respondé no para conservar el original.
5. Usá /salir. No repitas envíos inciertos. Consultá status y pending
   con la CLI de conversación según la guía de recuperación.

Estos son casos para evaluar, no resultados garantizados. Una frase libre
también puede producir NINGUNA. El modo admite los siete temas conocidos.
El olvido sigue siendo una operación local. Para conversar libremente usá
el modo --online por separado.

Validación offline desde Git Bash

```bash
uv run pytest -q apps/server/tests/unit/test_semantic_memory.py \
  apps/server/tests/integration/test_conversation_turns_integration.py -k semantic
```
