# Production deployment

The production Compose file builds static React assets for unprivileged Nginx, serves Django with Gunicorn, uses Celery workers and Beat, and adds a ClamAV scanner. It expects managed PostgreSQL and Redis endpoints, a private S3-compatible bucket, and an SMTP provider. Configure an HTTPS reverse proxy or load balancer in front of the loopback-bound web port. Restrict access to that port and have the edge overwrite the forwarded protocol header. The configuration has not been deployed to a production environment.

## Runtime variables

| Variables | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, `TRUSTED_ORIGINS`, `PUBLIC_URL` | Unique long secret, domain allowlist, HTTPS origin, and canonical email-link origin |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SSLMODE` | PostgreSQL settings, including certificate verification appropriate to your provider |
| `REDIS_URL` | Private authenticated Redis endpoint, use `rediss://` when supported by the provider |
| `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_REGION_NAME`, `AWS_S3_ENDPOINT_URL` | Private S3 storage. Prefer an attached workload identity with minimum object permissions |
| `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | SMTP transport, credentials and sender |
| `ADMIN_TOTP_SECRETS` | JSON mapping each production administrator email to its independently generated Base32 TOTP secret. Enroll each administrator out of band and protect the mapping as a secret |
| `SEMANTIC_MODEL`, `SEMANTIC_MODEL_DIR`, `SEMANTIC_REVISION`, `MAX_RESUME_BYTES` | Enable the pinned encoder, locate the artifacts, and constrain upload size |
| `CLAMD_HOST`, `MALWARE_SCANNER`, `REQUIRE_MALWARE_SCANNER` | Configure ClamAV or a local scanner executable. The production configuration fails closed |

Set the values in a protected `.env.production` or inject secrets through your deployment service. Keep `DEMO_MODE=0`, `DJANGO_DEBUG=0`, and `SECURE_COOKIES=1`. Use a fresh production database and credentials. Configure database snapshots and the object store lifecycle to reflect agreed retention requirements and recoverability.

```sh
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml run --rm backend python manage.py migrate --noinput
docker compose -f docker-compose.prod.yml run --rm backend python manage.py seed_taxonomy
docker compose -f docker-compose.prod.yml run --rm backend python manage.py fetch_semantic_model
docker compose -f docker-compose.prod.yml run --rm backend python manage.py createsuperuser
docker compose -f docker-compose.prod.yml up -d
```

Before accepting traffic, confirm the worker can scan a benign test document, the service returns healthy database and cache probes, and verification email reaches the recipient. At the edge, set rate limits for authentication and uploads in addition to the application throttle. A production release should add worker queue and task alerts, validate restore drills, and complete privacy, security, and accessibility reviews.

For CI deployment, configure protected GitHub environments for staging and production, a repository runner with access to the release process, and `DEPLOY_URL` / `DEPLOY_TOKEN`. The target service receives the tested revision and environment and must implement image deployment, migration sequencing, probes, and rollback. No deployment service credentials are included. Save the previous image tags before deploying. Roll back application images only when the previous application is compatible with the current schema. Use a planned database restore or forward migration for incompatible changes.

An AWS configuration can use CloudFront and private S3 for built assets, ECS Fargate for API/workers, RDS PostgreSQL, ElastiCache, private S3 for resumes, SES, Secrets Manager, and CloudWatch. Route 53 and ACM provide DNS and TLS. For a student demo, an isolated local Compose stack with Mailpit and the optional CPU model avoids paid infrastructure.
