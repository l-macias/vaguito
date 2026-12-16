# ADR-0015: Gemini Text Adapter

## Estado

En validacion.

## Contexto

Vaguito necesita ejecutar generacion de texto
mediante un proveedor real.

Las operaciones deben conservar control
economico, identidad persistente y autorizacion
transaccional.

Los mecanismos de reintento del transporte
pueden producir solicitudes adicionales.

Los modelos Gemini utilizan diferentes
configuraciones de razonamiento.

## Decision

- Mantener el SDK oficial para descubrimiento.
- Utilizar HTTPX para generacion REST.
- Restringir el origen HTTPS de Gemini.
- Validar identificadores de modelos.
- Resolver credenciales mediante referencias.
- Utilizar autenticacion mediante encabezados.
- Deshabilitar redirecciones automaticas.
- Deshabilitar proxies heredados del entorno.
- Deshabilitar reintentos del transporte.
- Configurar perfiles por proveedor y modelo.
- Admitir configuraciones de razonamiento
  mediante presupuesto o nivel.
- Solicitar una unica respuesta candidata.
- Limitar el presupuesto de generacion.
- No habilitar herramientas externas.
- Limitar el cuerpo de respuesta acumulado.
- Validar respuestas mediante Pydantic.
- Interpretar metadatos de consumo total.
- Preservar errores conocidos de proveedores.
- Conciliar resultados inciertos
  como consumo desconocido.
- Deshabilitar ejecucion real por defecto.

## Seguridad economica

El adaptador no verifica por si mismo
la gratuidad del proyecto.

La existencia de un perfil de ejecucion
no constituye una autorizacion economica.

La configuracion de razonamiento debe
verificarse por modelo antes de operar.

La reserva adicional no representa
una garantia absoluta de consumo.

El gateway conserva la responsabilidad
de autorizacion y conciliacion.

## Limitaciones

No se habilita inferencia real.

Los perfiles iniciales requieren verificacion
contra la Gemini Developer API.

No se garantiza ejecucion exactamente
una vez en el proveedor externo.

No se reutilizan conexiones HTTP
entre operaciones.

La persistencia de consumo no conserva
todavia todas las categorias de tokens.

Las respuestas multimodales, herramientas,
continuaciones y streaming permanecen
fuera del alcance inicial.

La conversacion no conserva actualmente
firmas de razonamiento del proveedor.

## Consecuencias

Validar el adaptador mediante MockTransport.

Completar las pruebas integrales con
el usage ledger persistente.

Confirmar condiciones economicas y
restricciones del modelo antes del
primer probe real.

No se requieren migraciones.
No se incorporan nuevas dependencias.

## Validacion final

Decision aceptada.

Adaptador Gemini REST validado localmente
mediante pruebas unitarias e integrales.

Transporte, autenticacion, configuracion,
interpretacion de respuestas y conciliacion
economica comprobados mediante simulacion.

Pendiente primera ejecucion real autorizada
y validacion integral mediante CI.
