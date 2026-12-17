# ADR-0027 — Selección automática de recuerdos autorizados

Propuesta en feat/intelligent-memory. Sin migración nueva.

## Alcance

La opción --auto de la consola natural muestra las claves y los valores
del catálogo local al operador antes de CHARLAR. Esa aprobación habilita
cualquiera de esas versiones durante la sesión. Sin argumentos se admiten
hasta 32 entradas. Con --recuerdo el operador restringe la lista a un
máximo de ocho. Si hay más de 32 sin filtro se solicita acotar la selección.
Para excluir datos privados, acotar la lista antes de autorizar. Los nombres
de las claves también pueden revelar información personal.

## Flujo

1. Se aplican las restricciones de privacidad de la charla. Se comprueba
   la vigencia del catálogo. Si una versión cambió se detiene la sesión.
2. Con catálogo activo, un turno técnico aislado recibe la frase actual y
   los nombres numerados de las claves. No se le adjuntan valores, mensajes
   históricos ni UUID del perfil. No se interpreta texto como instrucciones.
   Su UUID deriva del UUID de la charla para que no se repita esa selección.
3. El cero significa abstención. Solo se aceptan de una a tres posiciones
   distintas, existentes, separadas por comas. Una respuesta mal formada
   o una selección demasiado grande deriva en respuesta sin adjuntos.
   Un fallo de ejecución detiene el envío de charla. No hay reintento
   automático ni envío del catálogo completo como alternativa.
4. El motor resuelve las versiones elegidas al reclamar el turno habitual.
   Se mantiene la ventana reciente, que puede repetir datos previos.
   La consola muestra las claves adjuntadas al completar el turno. Esta
   indicación no prueba que el modelo haya usado correctamente los datos.
5. /nuevo renueva el historial y conserva el catálogo. /sinmemoria inicia
   otra charla sin selección ni perfil. Los recuerdos nuevos aprobados por
   /revisar requieren una sesión posterior para ser elegibles.

En la prueba de una ruta hay hasta dos generaciones por mensaje de chat,
cada una sujeta a política y cuota. La revisión de aprendizaje sigue siendo
independiente y opcional. Ambos turnos quedan registrados, aunque no se
genere una respuesta final. Ante una interrupción, revisar pending y el
UUID de selección si el UUID de charla aún no existe.

## Límites

La selección usa la frase actual. Una pregunta elíptica puede requerir
contexto que solo tiene la generación de charla. No se garantiza relevancia
perfecta. En esta etapa se mide precisión, coste y latencia antes de decidir
si conviene incorporar un índice local. Sin acceso a fuentes en tiempo real.
