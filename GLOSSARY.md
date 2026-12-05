# mPS — Work Orders

Gestión de partes de trabajo (mantenimiento, reparación o mejora) dentro de la estructura organizativa de una fábrica en el mlean Production System.

## Estructura organizativa

**Facility**:
Una fábrica de un cliente, con su propia zona horaria e idioma. Es la raíz de su árbol de Perimeters.
_Avoid_: Fábrica, planta, site

**Perimeter**:
Un área de una Facility (por ejemplo, área, línea o puesto de trabajo), organizada jerárquicamente en padre/hijo dentro de la misma Facility.
_Avoid_: Área, zona, sección

## Roles

Todo usuario pertenece a una única Facility, y sus roles solo existen dentro de ella.

**Operator**:
Un usuario con acceso de solo lectura a las Work Orders de un Perimeter y, por herencia, de todos sus descendientes.
_Avoid_: Member, operario (cuando se habla del rol), viewer

**Manager**:
Un usuario que gestiona un Perimeter y, por herencia, todos sus descendientes.
_Avoid_: Gestor, responsable, supervisor

**Administrator**:
Un usuario con acceso a todos los Perimeters de su Facility.
_Avoid_: Admin global, superusuario

## Partes de trabajo

**Work Order**:
Una tarea de mantenimiento, reparación o mejora que debe llevarse a cabo en un Perimeter.
_Avoid_: Parte, orden, ticket, tarea

**Creator**:
El usuario que creó una Work Order; es el único que puede verificarla.
_Avoid_: Autor, owner, solicitante

**Assignee**:
El usuario responsable de ejecutar una Work Order. No es un rol: es una relación con una Work Order concreta.
_Avoid_: Operario, operator (cuando se habla de la asignación), responsable

**Transition**:
Un cambio de estado de una Work Order, registrado con quién lo hizo y cuándo.
_Avoid_: Cambio de estado, status update, evento

**Verification**:
La aceptación definitiva por parte del Creator del trabajo de una Work Order COMPLETED. Una Work Order VERIFIED ya no cambia.
_Avoid_: Cierre, aprobación, validación

**Rejection**:
La devolución por parte del Creator de una Work Order de COMPLETED a IN_PROGRESS porque el trabajo no se considera terminado. Siempre lleva un motivo.
_Avoid_: Reapertura, rollback

## Alertas

**Alert**:
Un aviso por email a los Managers del Perimeter (y de sus ancestros) y al Administrator de la Facility cuando una Work Order CRITICAL lleva más de 24 horas en OPEN sin Assignee.
_Avoid_: Notificación, aviso, escalado
