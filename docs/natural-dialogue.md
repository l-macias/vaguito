# Guía de conversación natural

Usar una terminal interactiva en la raíz del repositorio. El comando
permanente exige configuración gratuita, ejecución habilitada y política
vigente para inferencia. No modifica los permisos por sí solo.

```bash
uv run python -X utf8 -m vaguito.cli.natural --recuerdo nombre --recuerdo comida_favorita
```

Omitir los argumentos para empezar sin recuerdos. Antes de escribir
CHARLAR, revisar la lista completa. Cada frase posterior se envía con la
selección completa y el historial reciente de esta charla. Cada turno
consume cuota. Enter en la autorización inicial cancela. El límite inicial
es de 20 turnos por sesión. Las comprobaciones locales de privacidad son
parciales. No ingresar secretos ni pegar bloques de texto.

- /nuevo empieza otra conversación conservando la selección actual.
- /sinmemoria empieza otra conversación sin adjuntar recuerdos.
- /salir termina la sesión. Ninguno de estos comandos borra registros.
- Para editar o borrar recuerdos usar la CLI local de memoria.

Si se interrumpe una ejecución, consultar pending y status con el UUID
mostrado. No repetir automáticamente una entrega incierta.

## Prueba manual

Pedir una recomendación que combine dos gustos. Pedir una alternativa
sin repetir el tema. Cambiar de tema y volver al anterior. Probar /nuevo
para verificar la separación del historial y /sinmemoria para retirar
el perfil. Una coincidencia de la respuesta por azar no demuestra acceso
a un recuerdo. Las pruebas con adaptador local inspeccionan cada solicitud.

El lanzador externo de validación usa la misma consola. Exige una única
ruta y un perfil, Gemini deshabilitado en reposo, política gratuita solo
para pruebas técnicas y evidencia vigente. Con otros procesos cerrados,
autoriza temporalmente inferencia para el modelo en la base compartida
durante cada turno y verifica la restauración antes de mostrar la respuesta.
Un cierre forzoso puede dejar la política temporal hasta su vencimiento
y exigir reponer la política original. No editar políticas en paralelo.

## Selección automática opcional

Con el proveedor autorizado, ejecutar desde la raíz del repositorio

```bash
uv run python -X utf8 -m vaguito.cli.natural --auto --aprender
```

Revisar la lista antes de autorizar CHARLAR. Para limitar el catálogo repetir
--recuerdo con cada clave permitida. Si la lista está vacía, se omite la
selección. Usar /sinmemoria para iniciar una conversación sin el selector.
Con el catálogo habilitado, la consulta adicional comparte la frase y los
nombres de las claves. El indicador de memoria adjunta muestra la selección
del mensaje actual. Probar una consulta indirecta sobre un gusto personal,
otra sobre un tema distinto y una pregunta general sin datos personales.
Ver [ADR-0027](adr/0027-contextual-retrieval.md).
