# Workframe

Workframe is a job portal with explainable matching. Candidates can search, save, apply, track their applications, and review resume-derived skills. Recruiters can verify a company, publish jobs, and manage a candidate pipeline. Administrators can approve recruiters, suspend accounts, and moderate postings.

## Start locally with Docker

Requirements are Docker with Compose v2 and a terminal. Copy `.env.example` to `.env`. Set unique values for `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD`. Run:

```sh
docker compose up --build -d
docker compose exec backend python manage.py seed_demo --password 'your-local-demo-password'
```

Open `http://localhost:3000` and use the password you supplied with `candidate@workframe.test`, `recruiter@workframe.test`, or `admin@workframe.test`. The seed command requires `DEMO_MODE=1`. It creates nine official-source India job listings for Amazon, Microsoft, and Wipro, plus five demo recruiters, 30 synthetic candidates, one administrator, and more than 100 skills. Listed salaries are shown only when published by the employer; otherwise they remain undisclosed. Applications for these roles continue on the employer's website. Re-seeding replaces the known fictional demo companies and their jobs; linked synthetic application and saved-job history is removed, while demo accounts and candidate profiles are retained. Demo files are under `docs/samples/`. Local verification/reset mail goes to Mailpit at `http://localhost:8025`.

### Build when Docker cannot reach PyPI

Use Python with pip on the host, outside Docker. From the project directory, download the pinned Linux wheels for your Docker engine:

```sh
python scripts/download_backend_wheels.py
```

Add `WORKFRAME_PIP_OFFLINE=1` to your existing `.env`, then run `docker compose up --build -d`. The backend build installs Python packages from the generated wheelhouse without accessing PyPI. Docker still needs access to its image registry and the frontend npm registry on an uncached build. If the download command also stalls on the host, run it on a network that can reach PyPI, then copy `backend/wheelhouse/` back before building. Use `--arch amd64` or `--arch arm64` when preparing the wheelhouse for a different Docker engine.

Compose runs the code packaged into each image. Rebuild with `docker compose up --build -d` after changing source files.

The demo starts with TF-IDF and structured scoring. To enable the pretrained semantic component, run the following, set `SEMANTIC_MODEL=sentence-transformers/all-MiniLM-L6-v2` in `.env`, then recreate the backend and workers:

```sh
docker compose exec backend python manage.py fetch_semantic_model
docker compose up -d --force-recreate backend worker beat
```

Click **Refresh matches** to score with the new model. Initial generation is slower because it embeds the active job corpus. The cloud preview has the semantic model enabled.

## Run without Docker

Install Python 3.12, Node 24, PostgreSQL 16 with pgvector, and Redis 7. Create a PostgreSQL database and role. An administrator must install the `vector` extension if the application role cannot create it. Export the variables in `.env` into each shell. On Windows, use PowerShell environment assignments and `.venv\Scripts\python.exe`. On macOS/Linux:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
cd backend
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py collectstatic --noinput
../.venv/bin/python manage.py seed_demo --password 'your-local-demo-password'
../.venv/bin/python manage.py runserver 127.0.0.1:8002
```

In separate terminals, run `../.venv/bin/celery -A config worker -l INFO` and optionally `../.venv/bin/celery -A config beat -l INFO` from `backend/`. On Windows, use WSL for the worker or `--pool=solo` for local-only testing. From `frontend/` run `npm ci && npm run dev`. By default Django writes development mail to `backend/mail/`.

## Repository layout

| Path | Contents |
| --- | --- |
| `frontend/src/` | React routes, account context, Axios client, reusable UI, dashboards |
| `backend/config/` | Django settings, route definitions, WSGI, Celery configuration |
| `backend/portal/` | Models, migration files, serializers, roles, API views, application transactions, background tasks |
| `backend/ml_engine/` | Document validation and extraction, taxonomy matching, TF-IDF scoring, ONNX semantic embedding |
| `backend/tests/`, `frontend/e2e/` | PostgreSQL-backed API tests and Playwright workflows |
| `docs/` | Architecture, deployment, sample resumes, generated OpenAPI schema, implementation report |
| `.github/workflows/` | CI and environment-gated deployment dispatch |

API docs are at `/api/docs/`, the versioned API is at `/api/v1/`, and operational probes are at `/health/live/` and `/health/ready/`. Request and response examples are in the [architecture guide](docs/architecture.md). Production rollout is in the [deployment guide](docs/deployment.md).

## Tests and demo walkthrough

Export PostgreSQL, Redis, and Django environment values. Run `pytest -q` from `backend/` and `npm test && npm run build` from `frontend/`. For browser tests, run `npx playwright install chromium`, start the services, set `WORKFRAME_DEMO_PASSWORD` to the same seed password, and run `npm run e2e`. Set `CHROMIUM_PATH` if using a compatible system Chromium. API tests create a separate PostgreSQL test database.

For a walkthrough, open the candidate dashboard, upload the sample DOCX, confirm or edit the proposed skills, and open a recommended job. Inspect the score breakdown and apply. Sign in with the recruiter account that owns the posting to shortlist the application, then open the candidate’s notifications. In the admin dashboard, review recruiter verification and job reports. Finish by showing the ownership regression tests and the difference between synthetic relevance metrics and production model evaluation.

Run `python manage.py evaluate_matching` on the seeded database for a reproducible synthetic ranking check. See the [implementation report](docs/implementation-report.md) for executed checks and remaining production work.
