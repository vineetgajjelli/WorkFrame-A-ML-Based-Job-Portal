# Architecture and API

```mermaid
flowchart LR
    Browser[React browser] --> Proxy[Vite or Nginx]
    Proxy --> API[Django REST Framework]
    API --> DB[(PostgreSQL and pgvector)]
    API --> Redis[(Redis)]
    Redis --> Worker[Celery worker]
    Worker --> DB
    API --> Storage[Private resume storage]
    Worker --> Storage
    Worker --> Scan[ClamAV in production]
    Worker --> Model[TF-IDF and MiniLM ONNX]
    Worker --> Mail[SMTP or local mailbox]
```

```mermaid
erDiagram
    USER ||--o| CANDIDATE_PROFILE : owns
    USER ||--o| RECRUITER_PROFILE : owns
    USER ||--o{ COMPANY : manages
    COMPANY ||--o{ JOB : lists
    JOB_CATEGORY ||--o{ JOB : groups
    JOB ||--o{ JOB_SKILL : requires
    SKILL ||--o{ JOB_SKILL : classifies
    CANDIDATE_PROFILE ||--o{ CANDIDATE_SKILL : confirms
    SKILL ||--o{ CANDIDATE_SKILL : classifies
    CANDIDATE_PROFILE ||--o{ RESUME : uploads
    CANDIDATE_PROFILE ||--o{ PROFILE_ENTRY : records
    CANDIDATE_PROFILE ||--o{ APPLICATION : submits
    JOB ||--o{ APPLICATION : receives
    APPLICATION ||--o{ APPLICATION_STATUS_HISTORY : records
    APPLICATION ||--o{ INTERVIEW : schedules
    CANDIDATE_PROFILE ||--o{ JOB_RECOMMENDATION : receives
    JOB ||--o{ JOB_RECOMMENDATION : ranks
    MODEL_VERSION ||--o{ JOB_RECOMMENDATION : describes
    USER ||--o{ NOTIFICATION : receives
    JOB ||--o{ JOB_REPORT : receives
```

```mermaid
sequenceDiagram
    participant C as Candidate
    participant A as API
    participant W as Worker
    participant R as Recruiter
    C->>A: Upload PDF or DOCX with consent
    A->>W: Queue private resume
    W->>W: Scan, extract and normalize recognized skills
    W-->>A: Record completion and proposed skills
    C->>A: Review and confirm skill IDs
    A->>W: Queue recommendation refresh
    W->>W: Score published, unexpired jobs
    C->>A: Apply and attach a reviewed resume
    A-->>R: Notify recruiter and persist submission
    R->>A: Update status
    A-->>C: Persist timeline event and notification
```

Role-to-action map

| Role | Public actions | Protected actions |
| --- | --- | --- |
| Candidate | Browse jobs and companies | Maintain profile, review resumes, inspect scores, apply, withdraw, export data |
| Recruiter | Browse jobs and companies | Manage company, jobs and authorized applications, schedule interviews |
| Administrator | Browse jobs and companies | Verify recruiters, suspend users, resolve reports, moderate postings, inspect taxonomy and audit records |

Candidates own their profile and resumes. A recruiter can access a completed, reviewed resume only through an application to a job they own that has not been withdrawn. Application submission, notification records, and status history commit within one transaction. The database prevents duplicate applications.

## API examples

1. Fetch `GET /api/v1/auth/csrf/`. Send the returned token as `X-CSRFToken` and persist cookies for requests to login, refresh, logout, verification, and reset endpoints.
2. Post `{"email":"candidate@workframe.test","password":"<local seed password>"}` to `/api/v1/auth/login/`. The access token arrives as JSON and the refresh token arrives in an HttpOnly cookie. Send the access token as `Authorization: Bearer …`.
3. Query `GET /api/v1/jobs/?q=Python&work_mode=remote&page=1`. Paginated collections have `count`, `next`, `previous`, and `results`.
4. Send `multipart/form-data` with `file` and `consent=true` to `POST /api/v1/candidates/me/resumes/`. Poll `GET /api/v1/resumes/{id}/status/`, then patch `/api/v1/resumes/{id}/` with `{"skill_ids":[1,2]}` to confirm the review.
5. Request `GET /api/v1/recommendations/jobs/`; apply via `POST /api/v1/jobs/{id}/apply/` with an optional `resume_id` and `cover_letter`.
6. A recruiter can patch `/api/v1/applications/{id}/status/` with `{"status":"shortlisted"}` when permitted by the application’s current status.

## Ranking details

The hybrid score gives 40% weight to skill coverage, 25% to MiniLM cosine similarity, 15% to TF-IDF cosine, 10% to experience, and 10% to preferences. Missing inputs reduce reported coverage, and available weights are renormalized. Skill coverage weights required skills twice as much as preferred skills before applying the recruiter’s importance weight. The profile summary, declared skills, confirmed resume skills, and self-reported projects and experience supply the comparison text. Identity fields and raw resume text are excluded. MiniLM embeds 254-token windows, mean-pools with the attention mask, and stores 384-dimensional vectors in pgvector. TF-IDF uses a corpus fingerprint and the fitted artifact is shared by queries for that corpus.

The score components use normalized percentages. They express job fit under the configured rubric and carry no estimate of the probability of being hired. The evaluation command treats jobs in a seeded candidate’s synthetic target category as relevant. Precision@5, recall@10, and nDCG@10 measure retrieval on that fixture. The profiles and titles deliberately echo category skills, so the fixture checks ranking behavior and cannot establish real-world relevance or fairness.
