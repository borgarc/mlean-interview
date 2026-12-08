# CLAUDE.md

## Agent skills

### Issue tracker

Issues y specs viven en GitHub Issues de `borgarc/mlean-interview` (CLI `gh`). See `docs/agents/issue-tracker.md`.

### Triage labels

Vocabulario por defecto: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` + `docs/adr/` en la raíz. See `docs/agents/domain.md`.

## Colección de Postman

Cuando un cambio toca la API (endpoint, método, campo, código de respuesta o permisos), `docs/work-orders.postman_collection.json` se actualiza en una rama y un PR propios, después del merge:

1. El PR del cambio de API deja la colección intacta; al ofrecerlo, avisa de que su actualización queda pendiente.
2. Cuando el usuario confirme el merge, crea desde `main` actualizado la rama `docs/postman-<nº ticket>`.
3. Cada caso nuevo lleva una petición con descripción y un test de su código de respuesta.
4. Está hecho cuando la colección, ejecutada en orden contra la app levantada (`docker compose up`), pasa todos sus tests. Sin Node en el host, con newman en Docker: `docker run --rm --network host -v "$PWD/docs:/etc/newman" postman/newman:6-alpine run work-orders.postman_collection.json` (los valores por defecto de las variables son los de la BD de dev; en otra, `--env-var clave=valor`).
