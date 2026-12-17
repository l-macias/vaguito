# Aprendizaje revisado

Usar la nueva revisión de Alembic luego de verificar un respaldo de SQLite.
El comando normal requiere autorización vigente para inferencia gratuita.

```bash
uv run python -X utf8 -m vaguito.cli.natural --aprender
```

El lanzador de pruebas externo activa la misma opción y gestiona permisos
temporales por turno. Conservarlo fuera del repositorio. Cerrar otros
procesos que usen la base durante la prueba.

1. Escribir CHARLAR y conversar. Para evaluar la extracción, mencionar un
   gusto estable propio y un deseo pasajero en mensajes separados. Evitar
   secretos y datos de terceros. Las frases ya viajan en la charla normal.
2. Usar /revisar. Solo se muestran las frases candidatas de esta sesión.
   ANALIZAR envía el lote en un turno técnico separado. Enter cancela.
3. Comparar cada propuesta con la frase que aparece sobre ella. GUARDAR
   acepta un recuerdo nuevo. Enter omite esa propuesta. Revisar también
   la clave sugerida. Una clave ocupada se conserva sin cambios.
4. Usar /salir. Para comprobar la persistencia, ejecutar
   `uv run python -m vaguito.cli.memory list`. Para usar una nueva clave
   añadir `--recuerdo CLAVE` al iniciar otra charla y revisar el perfil.

Las propuestas pendientes se descartan con /descartar, /nuevo, /sinmemoria
o /salir. Esos comandos no eliminan el historial ni recuerdos guardados.
La revisión admite hasta 20 frases, 512 bytes por frase, el límite de
contexto configurado y tres propuestas. Ante rechazo por tamaño, descartar
y evaluar un lote más breve. Una revisión fallida no se repite. Verificar
pending y status con el identificador técnico ante una interrupción.

Ver [ADR-0026](adr/0026-reviewed-learning.md) para el alcance del registro.
