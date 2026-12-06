# NetworkPilot

A local-first CRM that turns your own LinkedIn data export into a job-search plan: who to approach, why, what to say, when to follow up, and what happened. Your contact data stays on your machine (the only optional network calls are public job-board lookups), nothing is scraped, and **nothing is ever sent for you**. You copy a message and send it yourself.

> Not affiliated with LinkedIn. It reads the data archive that LinkedIn lets you download. No scraping, no browser automation, no auto-sending.

![overview](docs/screenshots/overview.png)
![analytics](docs/screenshots/analytics.png)

## Try the demo (no LinkedIn data, no GPU)
```bash
docker compose up --build        # UI http://localhost:3000, API http://localhost:8000
docker compose --profile observability up --build   # adds Prometheus :9090 and Grafana :3001
```
The demo loads a synthetic workspace and a mock AI provider. All names and companies are invented; any resemblance to real people is coincidental. Without Docker: `make demo-backend` and `make demo-frontend`.

## What it does
- **Safe import** of the LinkedIn archive (ZIP validated, streamed, never extracted, repeatable, with preview)
- **Explainable scoring** (0 to 100) from role, employer signals, hiring signals and message history
- **Referral radar**: companies you applied to or saved, and the people you know there
- **Instant drafts** from plain-English templates and your own proof points, with optional local-AI polish that must keep every fact
- **Follow-up manager** with rule-based timing (7, 14, 21 days, then pause), pipeline board and reply assistant that asks before changing anything
- **Analytics** computed from your own history, with confidence intervals and a "how this is calculated" note on every chart

## Architecture
```mermaid
flowchart LR
  B[Browser] --> FE[Next.js UI]
  FE -->|REST| BE[FastAPI]
  BE --> DB[(SQLite, WAL)]
  BE -->|HTTP| AI[Ollama or mock provider]
  BE -->|/metrics| P[Prometheus] --> G[Grafana]
```
Prompt and output management: [docs/prompt-engineering.md](docs/prompt-engineering.md).
See [docs/architecture.md](docs/architecture.md) and [docs/threat-model.md](docs/threat-model.md).

## The DevOps tour
| Area | Where |
|---|---|
| Containers: multi-stage, non-root, read-only filesystem, dropped capabilities | `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml` |
| CI: tests, ruff syntax check, eslint, type-check, build, `pip-audit`, `npm audit`, gitleaks, Trivy (backend and frontend images), backend image smoke test | `.github/workflows/ci.yml` |
| Static analysis and dependency updates | `codeql.yml`, `dependabot.yml` |
| Release workflow (configured, not yet run): GHCR images with provenance, SBOM and keyless cosign signing | `release.yml` |
| Observability: Prometheus metrics (route templates only, no personal data), alert rules, Grafana dashboards generated as code | `backend/app/metrics.py`, `ops/` |
| In-app System page: live latency, errors, memory, swap, model speed | `/system` |
| Reproducible Python dependencies | `backend/requirements.in` compiled with pip-tools |
| Security: host and origin checks, upload validation, backups with checksums, typed confirmation for destructive actions | `backend/app/main.py`, `backup.py` |


## Hiring signals
Optional and off by default. It reads public job-board APIs (Greenhouse, Lever, Ashby and SmartRecruiters publish documented ones) for company names you already know, with no login and no personal data. Workable (a public embed feed) and Workday (an undocumented internal endpoint) are experimental. Recruitee's careers API requires a token from 10 February 2027, so that integration is expected to stop working. Keep it slow, and respect each site's terms.

## Run it on your real data
Everything stays in `data/` (gitignored). Install Ollama, run `ollama pull qwen3:1.7b` (the default; `qwen3:4b` works better and can be chosen in Settings), then `./run.sh` and open the Import page. Never commit exports or screenshots of real contacts.

## Development
`make test` runs everything CI runs. `make lock` re-pins dependencies. `make dashboards` regenerates Grafana JSON.

## License
MIT
