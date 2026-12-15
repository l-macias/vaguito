# Desarrollo de Vaguito

## Objetivos

Vaguito debe mantener una arquitectura profesional,
escalable, segura, mantenible y de alto rendimiento.

La velocidad de implementación no debe comprometer
la calidad ni reducir el alcance aprobado.

## Arquitectura

- Monolito modular.
- Separación de responsabilidades.
- Inversión de dependencias.
- Tipado estricto.
- Configuración externa.
- Independencia de proveedores.
- Recursos asíncronos cuando corresponda.
- Archivos cohesivos y especializados.
- Sin abstracciones innecesarias.

## Configuración

No incorporar credenciales, identificadores de modelos,
direcciones de dispositivos ni configuraciones
operativas específicas dentro del código fuente.

Mantener una única fuente de verdad para cada dato.

## Seguridad

- No almacenar credenciales en Git.
- Validar entradas y resultados.
- Aplicar permisos mínimos.
- No ejecutar instrucciones arbitrarias generadas por IA.
- No habilitar servicios pagos sin autorización.
- No exponer dispositivos sin autenticación.

## Testing

Las pruebas deben ser reproducibles y aisladas.

No deben consumir cuotas reales de IA, modificar
bases de producción ni controlar dispositivos reales.

Incluir casos positivos, negativos y casos límite.

## Entrega de código

Durante el desarrollo asistido:

- Utilizar comandos compatibles con Git Bash.
- Proporcionar mkdir y touch para archivos nuevos.
- Indicar rutas completas relativas al repositorio.
- Entregar archivos completos para cada modificación.
- Explicar las decisiones técnicas.
- No reducir el alcance sin aprobación.
- Registrar explícitamente los pendientes.

## Definition of Done

- Requisitos cumplidos.
- Arquitectura respetada.
- Errores gestionados.
- Seguridad evaluada.
- Pruebas automatizadas aprobadas.
- Ruff y Pyright sin errores.
- Documentación actualizada.
- Deuda técnica registrada.
- CI aprobada.
- Cambios revisados antes del merge.

## Control de versiones

Utilizar GitHub Flow y Conventional Commits.

La rama main debe permanecer estable.

## Estrategia de testing selectivo

Durante el desarrollo local se ejecutaran las pruebas
nuevas y aquellas potencialmente afectadas por los cambios.

Durante la correccion de errores se priorizara la
ejecucion de las pruebas fallidas mediante pytest --lf.

Los cambios sobre componentes transversales requieren
validar sus dependencias y posibles regresiones.

La suite completa sera obligatoria en CI antes del merge.

Esta estrategia reduce los tiempos de desarrollo sin
reducir la cobertura ni los criterios de calidad.
