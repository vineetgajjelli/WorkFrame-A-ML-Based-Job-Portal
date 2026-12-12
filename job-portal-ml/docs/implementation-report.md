# Implementation report

Workframe is implemented in `/workspace/job-portal-ml` as a React and Django application backed by PostgreSQL and Redis. The cloud preview uses persistent PostgreSQL and Redis containers with the API, Celery worker and scheduler, and built frontend running on the workspace host.

## Completed workflows

- Public job search uses PostgreSQL full-text ranking, database filters, and server pagination. Companies and jobs come from the database.
- Candidates can register, verify email, change their profile, process PDF and DOCX resumes, confirm skills, refresh recommendations, save jobs, apply, track decisions, and withdraw eligible applications.
- Recruiters can manage company verification and jobs, review their authorized applications, download attached resumes, shortlist candidates, and schedule interviews.
- Administrators have analytics, verification, suspension and job moderation views, plus Django administration for taxonomy and operational records. Production admin logins require a configured TOTP code.
- Short-lived JWT access tokens stay in memory. Rotating refresh tokens use HttpOnly cookies with CSRF protection. The application also includes private file storage, configurable malware scanning, and in-app and optional email delivery.

## Verification in the cloud workspace

| Check | Observed result |
| --- | --- |
| PostgreSQL migrations and migration drift check | Applied through the pgvector extension and the full-text index; no model drift |
| Pytest | 10 passing tests covering auth, permissions, application workflow, moderation, resume formats, and ranking edge cases |
| React Testing Library | 3 passing tests covering search, job cards, and loading/error behavior |
| Playwright Chromium | 5 passing tests covering search, mobile layout, protected routes, resume review and matching, recruiter and admin views, and application shortlisting with candidate notification |
| Vite production build | Succeeded |
| Dependency audits | npm and pip-audit reported no known vulnerabilities in the locked dependencies |
| Local and production Compose file validation | Passed `docker compose config --quiet` for both |
| OpenAPI schema | Validated with zero errors or warnings |
| Liveness/readiness | HTTP requests succeeded; PostgreSQL and Redis readiness were healthy |

The tests use synthetic data. Compose image builds, the end-to-end production stack, live SMTP and object storage, ClamAV integration, and GitHub Actions execution were not verified in the workspace.

## Matching evaluation

The pretrained `all-MiniLM-L6-v2` ONNX encoder successfully generated 384-dimensional embeddings and populated stored component scores with semantic matching enabled. A sample backend candidate scored 87.2 for a seeded backend role, with 100% skill coverage and 66.1% semantic similarity. Those values describe a single synthetic example.

The 12-profile synthetic category check measured precision@5 of 1.000, recall@10 of 1.000 and nDCG@10 of 1.000. Candidate profiles were constructed from the same skill families used to generate the job catalog. Treat these as fixture checks. Validation against independently judged relevance, subgroup evaluation, and load testing remain outstanding.

## Known limits and production work

- Document extraction handles readable PDFs and DOCX, taxonomy aliases, contact hints and common section headings. OCR, detailed entity extraction, and fuzzy normalization are outstanding. The cloud preview uses synthetic data and scanner-free local mode.
- Vectors are stored in pgvector. Ranking currently scores the open corpus directly and does not yet use approximate nearest-neighbor retrieval. Large catalogs need a bounded retrieval and reranking stage, with measured recall and latency.
- The demo uses a file-based mailbox. Production SMTP, private object storage and retention rules require operator configuration. Account deletion is implemented; automated retention and archival policies are outstanding.
- Basic health probes and request logs are available. Production-grade alerting, worker supervision, backup/restore drills, staging and release-service configuration, accessibility review, and a security review are outstanding. Measured backend statement coverage was 69% overall and 80% across the core authentication, application, task, resume parsing, and scoring modules. CI enforces the 80% threshold on those modules.
- See the [deployment guide](deployment.md) for release steps and configuration. No paid resources were provisioned.
