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

## Continuidad entre sesiones

Leer primero [estado](PROJECT_STATUS.md), [roadmap](ROADMAP.md) y el ADR
de la etapa activa. Verificar el código y la situación de Git antes de
cambiar nada. Cuando una entrada histórica contradiga el repositorio actual,
documentar el desfase y basarse en el código para describir lo implementado.

```bash
git status --short --branch
git log --oneline -5
uv run alembic heads
```

Para desarrollo asistido en Windows, usar Git Bash desde la raíz y descargas
en `/d/Descargas/`. Entregar un ZIP de archivos completos nuevos o modificados
con rutas relativas. La extracción crea los directorios. Para altas manuales
incluir mkdir y touch. Separar lanzadores externos, no empaquetar entornos,
bases, respaldos ni credenciales. Mantener las explicaciones breves.

### Cierre de un bloque

1. Definir el comportamiento observable y las exclusiones de la etapa.
   No repetir entregas verificadas. Registrar ideas laterales como deuda.
2. Ejecutar Ruff, formato, Pyright y pytest selectivo si cambió código.
   Para documentación verificar enlaces, rutas, numeración y diff. Ante
   cambios de esquema usar copia de prueba, respaldo verificado y Alembic.
3. Separar evidencia de adaptadores simulados, pruebas reales en destino y
   resultados de CI. No confundir aprobación local con integración remota.
4. Actualizar el punto de reanudación, el ADR pertinente, las deudas y el
   hito si corresponde. Registrar alcance, límites y próxima prueba.
5. Revisar archivos y cambios, agrupar commits por responsabilidad y abrir
   PR por hito. Esperar CI completa antes del merge. Sincronizar main con
   fast-forward y verificar historial y diff antes de borrar la rama local.
   Si el merge fue squash, revisar equivalencia del contenido antes de
   decidir qué hacer con una rama que Git no considera integrada.

El próximo turno debe poder comenzar con el estado del repositorio y estos
documentos, sin depender de mensajes antiguos ni de memorias del asistente.
