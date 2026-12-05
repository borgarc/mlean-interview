# Closure table para la jerarquía de Perimeters

Todas las comprobaciones de permisos y todos los filtros de visibilidad preguntan por ancestros ("¿soy Manager de este Perimeter o de alguno de sus padres?") o por descendientes ("Work Orders de mis Perimeters y sus hijos"). Por eso la jerarquía se guarda en una closure table (pares ancestro–descendiente, incluido cada Perimeter consigo mismo) además del FK al padre. Así ambas preguntas se responden con un join indexado, sin recursión. La tabla se mantiene en la misma transacción que crea o mueve un Perimeter, siempre a través de la capa de servicio (la usan tanto el admin como el seed). Una tarea nocturna de Celery la recalcula y corrige cualquier diferencia, como red de seguridad.

## Considered Options

- **Solo FK al padre + CTE recursiva**: el modelo es más simple, pero cada petición lanza una consulta recursiva para resolver permisos.
- **Materialized path**: los descendientes salen con un `LIKE` por prefijo, pero los ancestros hay que calcularlos troceando la ruta, y mover un subárbol obliga a reescribir las rutas.
- **MPTT / nested sets**: cada inserción renumera buena parte del árbol. Descartada.
- **Closure table mantenida solo por la tarea nocturna**: descartada porque, hasta la siguiente ejecución, un Perimeter nuevo no hereda permisos y uno movido conserva permisos que ya no le corresponden. Durante el día habría fallos de permisos.

## Consequences

- No se puede escribir directamente en `Perimeter.parent` sin pasar por la capa de servicio, porque la closure table quedaría desactualizada hasta la noche.
