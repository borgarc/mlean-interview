# CLAUDE.md

## Agent skills

### Issue tracker

Issues y specs viven en GitHub Issues de `borgarc/mlean-interview` (CLI `gh`). See `docs/agents/issue-tracker.md`.

### Triage labels

Vocabulario por defecto: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` + `docs/adr/` en la raíz. See `docs/agents/domain.md`.

## Colección de Postman

Si un cambio toca la API (endpoint, método, campo, código de respuesta o permisos), actualiza `docs/work-orders.postman_collection.json` en el mismo PR: cada caso nuevo lleva una petición con descripción y un test de su código de respuesta. Está hecho cuando la colección, ejecutada en orden contra la app levantada (`docker compose up`), pasa todos sus tests.
