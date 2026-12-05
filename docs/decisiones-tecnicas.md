# Decisiones técnicas: sistema de Work Orders

Documento de decisiones para el reto del mPS. Explica cómo se ha diseñado el sistema de Work Orders, por qué así y qué se ha descartado.

- Vocabulario del dominio: [`GLOSSARY.md`](../GLOSSARY.md)
- Decisiones de arquitectura: [ADR 0001: closure table](adr/0001-closure-table-para-jerarquia-de-perimeters.md) · [ADR 0002: lectura limitada por Perimeter](adr/0002-lectura-de-work-orders-limitada-por-perimeter.md)
- Spec completa: [#21](https://github.com/borgarc/mlean-interview/issues/21) · Tickets: [#22–#32](https://github.com/borgarc/mlean-interview/issues?q=is%3Aissue+label%3Aready-for-agent)

> 🚧 Los apartados marcados como **pendiente** se completan con datos reales cuando termine la implementación (principalmente el ticket [#32](https://github.com/borgarc/mlean-interview/issues/32)).

---

## 1. Resumen

| Pregunta | Decisión |
|---|---|
| ¿Cómo se guarda la jerarquía de Perimeters? | **Closure table**, mantenida en la misma transacción y con una tarea nocturna de reconciliación |
| ¿Quién ve qué? | Rol en un Perimeter, que alcanza a sus descendientes. El **Assignee** ve sus Work Orders. El **Administrator** ve toda su Facility |
| ¿Cómo se aplica el permiso de lectura? | Como **filtro del queryset en SQL**, no comprobando objeto por objeto |
| ¿Cómo se pagina? | **Cursor**, sin `COUNT` ni `OFFSET` |
| ¿Cómo varía la respuesta? | `?view=list\|table\|expanded`, con **serializers por herencia** y prefetch específico de cada vista |
| ¿Cómo cambia el estado? | Creando una **Transition** como recurso anidado, con validación de la máquina de estados y bloqueo de fila |
| ¿Cómo se avisa de lo crítico desatendido? | Tarea **Celery Beat** cada 15 min, **idempotente** gracias a `alerted_at` |

---

## 2. Modelo de datos

```mermaid
erDiagram
    FACILITY ||--o{ PERIMETER : contiene
    FACILITY ||--o{ USER : emplea
    PERIMETER ||--o{ PERIMETER : "padre de"
    PERIMETER ||--o{ PERIMETER_CLOSURE : "ancestro en"
    PERIMETER ||--o{ PERIMETER_CLOSURE : "descendiente en"
    USER ||--o{ PERIMETER_ROLE : tiene
    PERIMETER ||--o{ PERIMETER_ROLE : "se asigna en"
    PERIMETER ||--o{ WORK_ORDER : "se ejecuta en"
    FACILITY ||--o{ WORK_ORDER : "desnormalizada"
    USER ||--o{ WORK_ORDER : "Creator"
    USER |o--o{ WORK_ORDER : "Assignee"
    WORK_ORDER ||--o{ TRANSITION : historial
    USER ||--o{ TRANSITION : "la realiza"

    FACILITY {
        bigint id PK
        string name
        string timezone
        string language
        datetime date_removed
    }
    PERIMETER {
        bigint id PK
        bigint facility_id FK
        bigint parent_id FK "nullable"
        string name
        datetime date_removed
    }
    PERIMETER_CLOSURE {
        bigint ancestor_id FK
        bigint descendant_id FK
        int depth
    }
    USER {
        bigint id PK
        bigint facility_id FK
        bool is_facility_admin
    }
    PERIMETER_ROLE {
        bigint user_id FK
        bigint perimeter_id FK
        string role "OPERATOR | MANAGER"
    }
    WORK_ORDER {
        bigint id PK
        bigint perimeter_id FK
        bigint facility_id FK "desnormalizada"
        text description
        string priority "LOW | MEDIUM | HIGH | CRITICAL"
        string status "OPEN | IN_PROGRESS | COMPLETED | VERIFIED"
        bigint assignee_id FK "nullable"
        bigint creator_id FK
        datetime due_date "UTC"
        datetime created_at
        datetime alerted_at "nullable"
        datetime date_removed
    }
    TRANSITION {
        bigint id PK
        bigint work_order_id FK
        string from_status
        string to_status
        bigint user_id FK
        datetime created_at
        text comment
    }
```

Notas:
- **Usuario propio con Facility.** Cada usuario pertenece a una sola Facility y sus roles solo existen dentro de ella. El modelo de usuario se define antes de la primera migración, porque cambiarlo después en Django es muy costoso.
- **Roles como conjunto cerrado** (`OPERATOR`, `MANAGER`) en una tabla de asignación Usuario ↔ Perimeter. El Administrator es un indicador del usuario dentro de su Facility.
- **Soft delete** con `date_removed` en un modelo base abstracto, con un manager por defecto que excluye los eliminados. Los índices son **parciales** (`WHERE date_removed IS NULL`), así que las filas eliminadas no ocupan espacio en ellos.
- **Las fechas se guardan en UTC.** La zona horaria y el idioma de la Facility solo se aplican al presentar los datos (por ejemplo, en el email de la Alert).

---

## 3. Decisiones de diseño orientadas al rendimiento

### 3.1 Jerarquía de Perimeters con closure table ([ADR 0001](adr/0001-closure-table-para-jerarquia-de-perimeters.md))

Todas las comprobaciones de permisos hacen una de dos preguntas sobre el árbol:
- *"¿Soy Manager de este Perimeter **o de algún ancestro**?"* (escritura)
- *"¿Qué Work Orders hay en mis Perimeters **y sus descendientes**?"* (lectura)

La closure table guarda **todos los pares (ancestro, descendiente)**, de modo que ambas preguntas se resuelven con un join indexado, sin recursión.

```mermaid
flowchart TD
    L[Loncheados] --> MB[Marca Blanca]
    L --> IB[Ibéricos]
    IB --> D[Despiece]
    IB --> T[Tratamiento]
    IB --> C[Corte]
    IB --> E[Envasado]
```

| ancestor | descendant | depth |
|---|---|---|
| Loncheados | Loncheados | 0 |
| Loncheados | Ibéricos | 1 |
| Loncheados | Corte | 2 |
| Ibéricos | Ibéricos | 0 |
| Ibéricos | Corte | 1 |
| Corte | Corte | 0 |
| … | … | … |

**Tamaño:** con unos 2.000 Perimeters por Facility y 4–5 niveles de profundidad salen unas 10.000 filas por Facility y unas 500.000 en total. Es una tabla pequeña y se lee en casi todas las peticiones.

**Mantenimiento:** solo se hace a través del **servicio de Perimeters** (crear, mover y eliminar), dentro de la misma transacción que el cambio. Lo usan tanto el Django admin como el `seed`. Una **tarea nocturna** recalcula la tabla a partir de los padres y corrige y registra cualquier diferencia, como red de seguridad.

> Se descartó mantenerla **solo** con la tarea nocturna. Hasta la siguiente ejecución, un Perimeter nuevo no heredaría permisos y uno movido conservaría permisos que ya no le corresponden. Serían fallos de permisos durante todo el día.

### 3.2 Facility desnormalizada en la Work Order

La Work Order guarda su Facility además de su Perimeter. Esto es **seguro** porque decidimos que el Perimeter de una Work Order **no se puede cambiar** (si se crea en el sitio equivocado, se elimina y se crea otra), así que la copia nunca se desincroniza. A cambio:
- El listado del **Administrator** es `WHERE facility_id = X`, sin pasar por el árbol.
- La **Alert** y los índices por Facility son directos.

### 3.3 Permisos como filtro del queryset, no comprobación por objeto

La lectura se resuelve **en una sola consulta SQL**, no cargando objetos y comprobándolos uno a uno en Python:

```mermaid
flowchart LR
    U[Usuario autenticado] --> A{¿Administrator?}
    A -- Sí --> F["WHERE facility_id = su Facility"]
    A -- No --> R["Perimeters donde tiene rol"]
    R --> CL["closure table → todos sus descendientes"]
    CL --> Q["WHERE perimeter_id IN (descendientes)<br/>OR assignee_id = usuario"]
    F --> L[Listado / detalle]
    Q --> L
```

```sql
-- Esquema de la consulta de visibilidad (usuario sin rol de Administrator)
SELECT wo.* FROM work_order wo
WHERE wo.date_removed IS NULL
  AND wo.facility_id = :facility
  AND (
        wo.perimeter_id IN (
          SELECT c.descendant_id
          FROM perimeter_role r
          JOIN perimeter_closure c ON c.ancestor_id = r.perimeter_id
          WHERE r.user_id = :user
        )
        OR wo.assignee_id = :user
      )
ORDER BY wo.created_at DESC, wo.id DESC
LIMIT :page_size;
```

- Los **filtros** del listado (estado, prioridad, Perimeter, fechas…) se aplican **sobre** este queryset, así que ningún filtro amplía lo que el usuario puede ver.
- Si una Work Order existe pero queda fuera del ámbito, la respuesta es **404, no 403**: no se revela que existe.
- La **escritura** es una única consulta de existencia: *"¿existe un rol MANAGER del usuario en algún ancestro del Perimeter?"* (closure table por descendiente). El permiso solo baja por el árbol, nunca sube.

### 3.4 Serializers por herencia y prefetch por vista

```mermaid
flowchart LR
    LS["WorkOrderListSerializer<br/>id, descripción, estado, prioridad"] --> TS["WorkOrderTableSerializer<br/>+ fecha límite, nombre de Perimeter, Assignee, Creator"]
    TS --> ES["WorkOrderExpandedSerializer<br/>+ Perimeter, Assignee, Creator anidados<br/>+ historial de Transitions"]
```

- Cada nivel **hereda** del anterior y solo añade campos: no se repite código y las tres representaciones son coherentes entre sí.
- Cada vista declara **qué relaciones necesita**, y el queryset aplica solo esos `select_related` / `prefetch_related`. `list` no hace joins que no usa, y `expanded` no provoca N+1.
- Se usa `?view=` y no `?format=` porque DRF reserva `format` para elegir el renderer (JSON o API navegable).
- Hay un test que lo garantiza: el número de queries de cada vista es **el mismo con dos tamaños de página distintos**.

### 3.5 Ciclo de vida con Transitions como recurso anidado

```mermaid
stateDiagram-v2
    [*] --> OPEN: crear (Manager)
    OPEN --> IN_PROGRESS: Assignee / Manager / Administrator<br/>(requiere Assignee)
    IN_PROGRESS --> COMPLETED: Assignee / Manager / Administrator
    COMPLETED --> VERIFIED: Verification (solo el Creator)
    COMPLETED --> IN_PROGRESS: Rejection (solo el Creator, con motivo)
    VERIFIED --> [*]
```

- `POST /api/work-orders/{id}/transitions/` **crea una Transition**, y eso es lo que cambia el estado. `GET` sobre la misma URL devuelve el historial. Es una ruta anidada, como pide el enunciado.
- Valida en este orden: que la transición esté permitida, que el actor tenga permiso y que haya Assignee (para empezar). Bloquea la fila con `select_for_update`, así que dos peticiones simultáneas no dejan la Work Order en un estado incoherente.
- El historial es **append-only**: sirve como auditoría y guarda el motivo de cada Rejection.
- Como una Work Order **nunca vuelve a OPEN**, el tiempo que lleva en OPEN se mide desde `created_at` y la Alert no necesita consultar el historial.

---

## 4. Trade-offs

| Decisión | Alternativas consideradas | Por qué se descartaron |
|---|---|---|
| **Closure table** para la jerarquía | FK al padre + CTE recursiva; materialized path; MPTT / nested sets | CTE: una consulta recursiva en cada petición. Materialized path: los ancestros hay que sacarlos troceando la ruta y mover un subárbol reescribe rutas. MPTT: cada inserción renumera media tabla |
| Closure table **mantenida en la transacción** + tarea nocturna | Mantenerla solo con la tarea nocturna | Durante el día habría permisos incorrectos (Perimeters nuevos sin herencia, movidos con permisos antiguos) |
| **Lectura limitada por Perimeter** ([ADR 0002](adr/0002-lectura-de-work-orders-limitada-por-perimeter.md)) | Lectura para todos los autenticados (literal del enunciado) | Una instalación mezcla Facilities de distintos clientes, así que se elige aislamiento y mínimo privilegio. Es una **desviación consciente** del enunciado |
| **Assignee de cualquier usuario de la Facility**, que ve su Work Order | Exigir que el Assignee tenga rol en el Perimeter | Los equipos transversales (mantenimiento) obligarían a dar roles de más. Además, si al Assignee le quitan el rol, se quedaría sin poder ver su propia Work Order |
| **Roles como conjunto cerrado** | Role configurable con permisos granulares; Groups/Permissions de Django | Añaden complejidad sin aportar nada a los requisitos |
| **Administrator por Facility** | Administrator global de la instalación | Con 50 Facilities de distintos clientes, un administrador global es la excepción, no la regla |
| **Paginación por cursor** | Page number con `COUNT` | `OFFSET` lee y descarta todas las filas anteriores, y `COUNT(*)` sobre 500.000 filas en cada petición es caro. Se pierde el salto a una página concreta y el total; el volumen se acota con filtros |
| **`?view=`** | `?format=`; endpoints distintos por vista | `format` está reservado por DRF. Tres endpoints duplicarían rutas y permisos |
| **Transition como recurso anidado** | Acción `POST /{id}/transition/` más un campo con el historial | El recurso da el historial gratis con `GET` y encaja con las "rutas anidadas" que pide el enunciado |
| **Ciclo estricto** (sin saltos) **con Rejection** | Ciclo permisivo; ciclo sin vuelta atrás | Los saltos harían que el estado no reflejara si alguien empezó realmente. Sin Rejection, un trabajo mal hecho obligaría a crear otra Work Order |
| **Perimeter de una Work Order inmutable** | Permitir moverla | Moverla exigiría permisos sobre dos Perimeters y rompería la Facility desnormalizada |
| **Una sola Alert** por Work Order (`alerted_at`) | Recordatorio repetido cada 24h | El aviso cada 15 minutos sería ruido. Un recordatorio periódico queda como mejora |

---

## 5. Escalabilidad

### 5.1 Volumen de referencia

| | Por Facility | Instalación (×50) |
|---|---|---|
| Perimeters | ~2.000 | ~100.000 |
| Filas de la closure table | ~10.000 | ~500.000 |
| Usuarios | ~1.000 | ~50.000 |
| Work Orders históricas | ~500.000 | **~25.000.000** |
| Work Orders activas | ~2.500 | ~125.000 |

La tabla grande es la de **Work Orders**. Todo lo demás cabe en memoria.

### 5.2 Estrategia de queryset

1. **Primero se reduce y luego se ordena.** Toda consulta va acotada por Facility (directamente o vía los Perimeters del usuario) y por `date_removed IS NULL`.
2. **El cursor evita `OFFSET` y `COUNT`.** Cada página es `WHERE (created_at, id) < (cursor) ORDER BY … LIMIT n`, que se resuelve recorriendo un índice. La página 1 y la 1.000 cuestan lo mismo.
3. **Joins mínimos según la vista.** `list` no hace joins; `table` y `expanded` añaden solo lo que pintan.
4. **El número de queries no depende del tamaño de página** (verificado en tests).

### 5.3 Índices propuestos

Todos son **parciales** con `WHERE date_removed IS NULL`.

| Índice | Para qué |
|---|---|
| `(facility_id, created_at DESC, id DESC)` | Listado del Administrator y orden del cursor |
| `(perimeter_id, created_at DESC, id DESC)` | Listado de usuarios con rol (por Perimeter descendiente) |
| `(assignee_id, created_at DESC)` | Visibilidad por asignación y filtro por Assignee |
| `(facility_id, due_date, id)` | `?ordering=due_date` |
| `(facility_id, status, created_at DESC)` | Filtro por estado, el más habitual (activas frente a históricas) |
| `(created_at) WHERE priority='CRITICAL' AND status='OPEN' AND assignee_id IS NULL AND alerted_at IS NULL` | Consulta de la Alert: un índice diminuto que solo contiene las candidatas |
| Closure: `UNIQUE (ancestor_id, descendant_id)` + `(descendant_id, ancestor_id)` | Descendientes (lectura) y ancestros (escritura, destinatarios de la Alert) |
| Transition: `(work_order_id, created_at)` | Historial de una Work Order |

### 5.4 Planes de ejecución

> 🚧 **Pendiente (#32).** Pondré aquí los `EXPLAIN ANALYZE` sobre datos generados por el `seed` (volumen de una Facility y página profunda por cursor) para estos casos:
> - Administrator, listado por defecto
> - Operator con un subárbol grande
> - Filtros por estado + prioridad + rango de fechas
> - Consulta de la Alert
>
> Y ajustaré la tabla de índices según lo que use realmente el planificador.

### 5.5 Si el volumen sigue creciendo

- **Particionado** de Work Orders por Facility (o por rango de `created_at`) cuando la tabla supere el tamaño cómodo para un índice B-tree único.
- **Archivado** de Work Orders VERIFIED antiguas en una tabla fría, de modo que el listado normal solo toque lo reciente.
- **Réplicas de lectura** para los listados, ya que la carga es mayoritariamente de lectura.
- **Caché** del conjunto de Perimeters visibles por usuario, invalidada cuando cambian los roles o el árbol.

---

## 6. Alert de Work Orders CRITICAL desatendidas

```mermaid
sequenceDiagram
    participant Beat as Celery Beat
    participant Task as Tarea de Alert
    participant DB as PostgreSQL
    participant Mail as Email
    Beat->>Task: cada 15 min
    Task->>DB: CRITICAL + OPEN + sin Assignee + sin alerted_at + creadas hace más de 24h (índice parcial)
    loop por cada Work Order
        Task->>DB: Managers del Perimeter y ancestros (closure) + Administrator
        Task->>Mail: email en el idioma de la Facility, horas en su zona horaria
        Task->>DB: alerted_at = now (misma transacción)
    end
```

- **Idempotente:** `alerted_at` evita reenvíos tanto entre ejecuciones como ante reintentos de Celery.
- **Barata:** el índice parcial solo contiene las candidatas, que normalmente son muy pocas.
- **Testeable sin broker:** los tests llaman a la tarea directamente y comprueban `mail.outbox`.

---

## 7. Desarrollo con IA

He usado Claude Code con un flujo de *skills* de ingeniería (las de Matt Pocock) que separa **decidir** de **implementar**:

```mermaid
flowchart LR
    G["Rondas de preguntas<br/>(grill-with-docs)"] --> D["GLOSSARY.md + ADRs"]
    D --> US["User stories por epic<br/>issues 4–19"]
    US --> S["Spec<br/>(to-spec) issue 21"]
    S --> T["Tickets verticales<br/>(to-tickets) issues 22–32"]
    T --> I["Implementación<br/>(implement + tdd + code-review)"]
```

1. **Rondas de preguntas (grilling).** La IA me preguntó en rondas por cada decisión abierta, siempre con una recomendación, y yo decidía. Varias decisiones importantes **salieron de corregirla**:
   - El Administrator es **por Facility**, no global.
   - La lectura se limita por Perimeter.
   - El ciclo admite **Rejection**.
   - La closure table frente al materialized path que proponía la IA.
   - La IA, a su vez, me hizo ver que mantener la closure table **solo** con una tarea nocturna abría un hueco de permisos.
2. **Lenguaje del dominio.** Mientras se decidía, se iba escribiendo [`GLOSSARY.md`](../GLOSSARY.md). Por ejemplo, separamos **Operator** (rol) de **Assignee** (persona asignada), que el enunciado mezcla como "operario". También se escribieron los ADRs de las decisiones difíciles de revertir.
3. **De epics a spec y tickets.** Primero hice user stories por epic (#4–#19). Después las consolidé en una spec ([#21](https://github.com/borgarc/mlean-interview/issues/21)) y la partí en **tickets verticales** con dependencias nativas de GitHub ([#22–#32](https://github.com/borgarc/mlean-interview/issues?q=is%3Aissue+label%3Aready-for-agent)). Las user stories originales están cerradas con un enlace a lo que las reemplaza.
4. **Testing acordado de antemano.** Antes de implementar fijamos los *seams*: la API HTTP como punto de entrada principal y, para lo que la API no alcanza, la tarea de Celery, el servicio de Perimeters y el `seed`. Los criterios Dado/Cuando/Entonces de los tickets se convierten directamente en tests.
5. **Implementación.**
   > 🚧 **Pendiente:** cómo fue la implementación ticket a ticket (TDD, revisiones, qué tuve que corregir de lo que generó la IA).

**Mi papel:** tomar las decisiones de producto y de arquitectura, revisar cada PR y corregir a la IA cuando su recomendación no encajaba con cómo funciona una fábrica. **El papel de la IA:** sacar a la luz las decisiones implícitas, proponer alternativas con sus trade-offs, mantener la documentación al día y escribir el código y los tests.

---

## 8. Qué haría diferente con más tiempo o en producción

- **Autenticación real** (OIDC/SSO corporativo, tokens) en lugar de la de DRF por defecto.
- **Administrator global** o multi-Facility para los equipos centrales del cliente, y **usuarios con roles en varias Facilities**.
- **Recordatorios de la Alert** cada 24h mientras siga sin asignar, y **escalado** a niveles superiores del árbol.
- **Notificaciones** al Assignee cuando se le asigna una Work Order o cuando se rechaza su trabajo.
- **Reapertura** controlada de Work Orders VERIFIED y **mover** Work Orders entre Perimeters, con permisos sobre ambos.
- **Traducción de la API** (mensajes de error) a los 24 idiomas, no solo del email.
- **API de Perimeters y roles** para gestionarlos sin el admin.
- **Particionado y archivado** de Work Orders (ver 5.5) y **observabilidad**: métricas de latencia por endpoint y alertas sobre queries lentas.
- **Auditoría** completa (quién editó qué campo), no solo de cambios de estado.
- **Rate limiting** y límites de tamaño de página.
