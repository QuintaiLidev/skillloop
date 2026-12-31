# Deployment

SkillLoop can be deployed as a private MVP for personal study. The intended
cloud use case is simple: open `/app` from a phone browser, review cards, submit
practice attempts, and keep records in SQLite on persistent storage or a
configured PostgreSQL database.

HTTP Basic Auth is the minimum protection layer for this private MVP. It is not
a full account system, and it does not provide user registration, sessions, or
per-user permissions.

## Required Environment Variables

Set these variables in the deployment platform before exposing the app:

```text
SKILLLOOP_AUTH_ENABLED=true
SKILLLOOP_AUTH_USERNAME=change-me
SKILLLOOP_AUTH_PASSWORD=change-me
SKILLLOOP_DATABASE_PATH=/persistent/offerforge/offerforge.db
```

Use a strong private username and password. The values above are placeholders.

`SKILLLOOP_DATABASE_PATH` points SQLite at the database file. Locally, the
legacy `data/offerforge.db` filename is retained so the rename does not orphan
existing data. Existing `OFFERFORGE_*` variables remain compatibility aliases. The
default remains `data/offerforge.db`; in the cloud, point it at a mounted
persistent disk or volume.

## Start Commands

For production-style deployment, use the platform-provided `PORT`:

```sh
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

For local development:

```sh
python -m uvicorn app.main:app --reload
```

## Database Persistence

SQLite remains the default for local development. If deploying SQLite, the
file must live on a persistent disk or volume.

Do not commit the production database to Git. If the platform rebuilds or
replaces the container without a persistent disk, the data will be lost.

To use an external PostgreSQL database instead, set `SKILLLOOP_DATABASE_URL`
using your platform's secret/environment management, not in Git. The URL can
use an implicit `postgresql://` (or `postgres://`, which is normalized); the app
selects the installed `psycopg2` driver explicitly. `SKILLLOOP_DATABASE_URL`
takes precedence over legacy `OFFERFORGE_DATABASE_URL`, then `DATABASE_URL`,
then local SQLite. Keep production and staging credentials, databases, and
configuration separate. Never run pytest, seed/import exercises, or the CI
PostgreSQL fixture against any production database.

## Release gate (before deploying)

The release workflow (`.github/workflows/verify.yml`) checks each pull request
and each push to `main`. It uses Python 3.11.9 (the production baseline in
`.python-version`), hash-locked runtime and test dependencies, and a disposable
PostgreSQL 16 fixture with no external provider credentials (the service image
is pinned by digest). The PostgreSQL
smoke uses the same app entry point as production and verifies a fresh schema,
Basic Auth, a synthetic card and practice attempt over HTTP, and their exact
persistence across a full app restart. It never uses production data. The
SQLite/unit/grader-evaluation tests run in a separate environment and reject
unexpected skips; the schema fixture validates its database is disposable.
This checks a new PostgreSQL database, not migration of a pre-existing
production schema, hosted infrastructure, or live AI provider quality.

Health alone is not database acceptance: `/api/v1/health` is a static
application response, not an ongoing database query.

The inputs `requirements.in` and `requirements-dev.in` retain dependency
bounds. Regenerate the complete universal locks in `requirements.txt` and
`requirements-dev.txt` with uv 0.13.15 when intentionally updating packages:

```sh
uv pip compile --python-version 3.11.9 --universal --generate-hashes --no-annotate requirements.in -o requirements.txt
uv pip compile --python-version 3.11.9 --universal --generate-hashes --no-annotate -c requirements.txt requirements-dev.in -o requirements-dev.txt
```

Review changes to both locks; CI verifies the entire runtime dependency set is
also present at identical versions in the dev environment, and that direct
inputs match installed versions. In each environment, CI also runs an offline
pip dry run against its own input file. This detects a missing runtime package
or extra even if it happens to be present in the dev environment.
Fresh install commands are
`python -m pip install --require-hashes -r requirements.txt` for runtime and
`python -m pip install --require-hashes -r requirements-dev.txt` for tests.
Use separate virtual environments for runtime-only smoke and tests. The
runtime lock is also the existing Render build input; a plain pip install
from it enforces the included hashes. The universal lock is validated on the
Linux CI target; other platforms should be checked before claiming support.

A local PostgreSQL smoke requires a fresh dedicated disposable PostgreSQL 16
service on loopback, with synthetic DB and user `skillloop_ci` and password
`ci_only`; these values are not valid live credentials. It refuses external
URLs, conflicting database settings or a nonempty fixture. In a clean runtime
virtual environment, run:

```sh
SKILLLOOP_DATABASE_URL=postgresql://skillloop_ci:ci_only@127.0.0.1:5432/skillloop_ci \
  python -m scripts.ci_postgres_smoke
```

A successful local smoke or pytest is not a hosted-CI result. Before enabling
GitHub required checks or Render **After CI Checks Pass**, verify the actual
`release-gate` job appears and succeeds on the candidate PR and resulting
`main` commit. Check that Render's Python version (including any `PYTHON_VERSION`
override), build command and start command match the verified target, and that
staging uses the same runtime/dependency versions. Enable the required check
and Render deployment gate only after owner review; keep deployment settings
unchanged until then. Do not bypass a failed or missing release check. Render
may treat skipped/neutral checks as satisfying its trigger, so the mandatory
job must run for every relevant push and must not tolerate failures.

## Smoke Test Checklist

After deployment, verify:

- `GET /api/v1/health` returns `200`.
- `/docs` requires authentication when Basic Auth is enabled.
- `/app` requires authentication when Basic Auth is enabled.
- After login, `/app` opens in a phone browser.
- `GET /api/v1/reviews/today` returns data.
- `POST /api/v1/practice-attempts` can submit a practice attempt.
- For a disposable test database, after an app restart the expected records
  still exist; verify the configured backend, not just the health endpoint.

## Security Notes

- Cloud deployment must enable Basic Auth.
- Do not use default or placeholder credentials.
- Do not commit `.env`.
- Do not commit database files.
- Do not expose private study records to the public internet without protection.

## Platform Notes

SkillLoop is not tied to a single platform. Render, Railway, Fly.io, and
similar services can work if they support:

- Python 3.11+
- Environment variables
- Persistent disks or volumes (SQLite) or an external PostgreSQL database
- Custom start commands
