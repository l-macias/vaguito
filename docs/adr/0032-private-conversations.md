# ADR-0032 — Conversación, aprendizaje y recuperación privados

Etapa 05.3b · 17 de diciembre de 2026. Amplía [ADR-0031](0031-private-memory.md).

## Propiedad

La migración `c78f104a9de2` agrega conversation_owners sin modificar los
registros de la 05.2. Una conversación sin vínculo pertenece al histórico
del operador. El motor privado inserta conversación, pertenencia y sesión
en una transacción. No existe reasignación automática ni se deduce identidad
a partir de un mensaje. Se impide volver al esquema anterior si hay vínculos
privados, porque al quitarlos quedarían visibles para el operador.

La pertenencia identifica a una persona dentro de un hogar. La sesión
distingue dos charlas incluso en la misma terminal. El identificador de
sesión es una referencia de correlación interna. Su emisión persistente y
la autenticación de terminales se implementarán en la 05.4.

## Operaciones

- build_private_dialogue utiliza el mismo perfil para memoria, selector,
  turnos normales y técnicos, aprendizaje y recuperación. Crear un objeto
  por sesión y descartarlo al cambiar de hablante.
- El repositorio filtra por pertenencia y sesión antes de cargar mensajes.
  El selector comprueba la conversación antes de consultar al proveedor.
  La consola histórica queda excluida de los historiales particulares.
- El motor comprueba el acceso después de armar el contexto y antes de
  entrar al generador. Una denegación en ese punto cierra el turno sin
  reserva. Si ya llegó una respuesta válida, el motor conserva la conciliación
  y el turno antes de comprobar permiso de salida. Nunca reenvía por revocación.
- El aprendizaje coteja cada frase con un mensaje de usuario completado de
  la sesión antes de consultar y al volver. Para guardar, verifica otra vez
  el origen y el turno técnico de revisión. Inserta recuerdo y procedencia
  juntos. Un error al aprobar invalida las propuestas restantes.
- Tras rotar sesión, el titular puede consultar estados y resolver pendientes
  de la misma pertenencia sin recuperar mensajes antiguos. Siguen vigentes
  la confirmación explícita, evidencia, antigüedad y exclusión de ejecución.
  El cierre no expone texto ni repite solicitudes.

## Alcance de las pruebas

SQLite y registro económico reales en bases temporales. Proveedor e identidad
simulados. Se ensayan aislamiento entre personas, cruce de UUID, revisión
interrumpida, pérdida de acceso antes y después de generar, conciliación,
rotación, recuperación y bloqueo de reversión con conversaciones privadas.

La comprobación previa al generador no es atómica con el envío de red ni
con cada intento interno de fallback. Mantener la consola del operador local
y no exponer el servicio privado hasta implementar y probar la autenticación
y la revocación en el transporte. No ejecutar una versión anterior del
servidor sobre datos privados, porque omitiría los filtros de propiedad.
