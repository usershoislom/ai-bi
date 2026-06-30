# Deployment — production environment variables

The backend code is production-ready. The **only** remaining step is injecting
environment variables into the production container. Secrets are deliberately
**not** in git, so they must be set on the server (or via GitLab CI/CD variables).

Without these, production will: (a) redirect `/` to `http://localhost:8082`, and
(b) return `401 invalid_client` on SSO login.

## Required variables

| Variable | Value | Why |
|---|---|---|
| `oneID_CLIENT_SECRET` | the SSO confidential-client secret for `ai-bi.conf.web` | Without it, token exchange → 401 |
| `DJANGO_DEBUG` | `False` | Disables debug pages and the localhost redirect |
| `DJANGO_SECRET_KEY` | a long random string (50+ chars) | Django security |
| `LLM_ENDPOINT` | `https://p001-w003-runai-p001.runai-inference.dc.uz/v1` | AI inference endpoint |
| `X-Api-Key` | the MCP data-tools API key | Lets the agent fetch real data |

Generate a secret key:
```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

## Option A — server access (SSH)

In `/srv/project/ai-medinsight/backend/docker-compose.yaml`, add to the
`backend` service:

```yaml
services:
  backend:
    environment:
      oneID_CLIENT_SECRET: "<the SSO secret>"
      DJANGO_DEBUG: "False"
      DJANGO_SECRET_KEY: "<long random string>"
      LLM_ENDPOINT: "https://p001-w003-runai-p001.runai-inference.dc.uz/v1"
      X-Api-Key: "<the MCP key>"
```

Then redeploy:
```bash
cd /srv/project/ai-medinsight/backend
docker compose up -d --force-recreate
```

## Option B — no SSH, via GitLab CI/CD variables

1. In GitLab: **Settings → CI/CD → Variables**, add each variable above as a
   **masked, protected** variable (same names).
2. Update the `devploy_dev` job in `.gitlab-ci.yml` to write them into the
   server's `docker-compose.yaml` during deploy (using `yq`, like the image tag
   already is).

## Verify it worked

```bash
docker exec ai_medinsight_backend printenv | grep -E "oneID_CLIENT_SECRET|DJANGO_DEBUG"
```

Then opening `https://api-biai-ssv.med-uic.uz/` should return:
```json
{ "service": "med-insight backend", "status": "ok" }
```
(no more localhost redirect), and SSO login should succeed.

## SSO console

Register the production redirect URI for client `ai-bi.conf.web`:
```
https://biai-ssv.med-uic.uz/auth/callback
```
```
