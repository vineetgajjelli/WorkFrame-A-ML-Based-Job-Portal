import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import joblib
from django.conf import settings
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from portal.models import Job, JobRecommendation, ModelVersion, TextEmbedding
from .semantic import encode

WEIGHTS = {"skills": .40, "semantic": .25, "text": .15, "experience": .10, "preferences": .10}


def weighted_score(parts):
    known = {name: min(1, max(0, score)) for name, score in parts.items() if score is not None}
    coverage = sum(WEIGHTS[name] for name in known)
    return (round(100 * sum(known[name] * WEIGHTS[name] for name in known) / coverage, 1)
            if coverage else None, round(coverage * 100))


def job_text(job):
    return " ".join([job.title, job.description, job.responsibilities, job.qualifications,
                     *(item.skill.name for item in job.requirements.all())])


@lru_cache(maxsize=1)
def corpus(documents):
    digest = hashlib.sha256(json.dumps(documents).encode()).hexdigest()
    directory = Path(os.getenv("MODEL_ARTIFACT_ROOT", settings.BASE_DIR / "artifacts"))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    artifact = directory / f"tfidf-{digest}.joblib"
    if artifact.exists():
        vectorizer = joblib.load(artifact)
    else:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True,
                                     token_pattern=r"(?u)(?<!\w)\.?\w[\w.+#/]*")
        vectorizer.fit(documents)
        with NamedTemporaryFile(dir=directory, delete=False) as temporary:
            joblib.dump(vectorizer, temporary)
        os.replace(temporary.name, artifact)
    return digest, vectorizer, vectorizer.transform(documents)


def embedding(key, text):
    fingerprint = hashlib.sha256(f"{settings.SEMANTIC_MODEL}:{settings.SEMANTIC_REVISION}:{text}".encode()).hexdigest()
    saved = TextEmbedding.objects.filter(owner_key=key, checksum=fingerprint).first()
    if saved:
        return saved.vector
    vector = encode(text)
    if vector is None:
        return None
    TextEmbedding.objects.update_or_create(owner_key=key, defaults={"checksum": fingerprint, "vector": vector})
    return vector


def preferences(candidate, job):
    locations = {location.casefold() for location in candidate.preferred_locations}
    checks = []
    if locations:
        checks.append(job.location.casefold() in locations or job.work_mode == "remote")
    for preferred, actual in ((candidate.preferred_job_type, job.employment_type),
                              (candidate.preferred_work_mode, job.work_mode),
                              (candidate.preferred_category, job.category.slug)):
        if preferred:
            checks.append(preferred == actual)
    if candidate.expected_salary is not None and job.maximum_salary is not None and candidate.preferred_currency == job.currency:
        checks.append(job.maximum_salary >= candidate.expected_salary)
    return sum(checks) / len(checks) if checks else None


def compute(candidate, jobs):
    jobs = list(jobs)
    if not jobs:
        return []
    resume = candidate.resumes.filter(confirmed=True, processing_status="completed").order_by("-created_at").first()
    skills = set(candidate.skills.values_list("name", flat=True))
    if resume:
        skills.update(resume.confirmed_skills.values_list("name", flat=True))
    # Use explicitly reviewed skills and profile fields. Contact details and raw resume text stay out of ranking.
    profile = " ".join([candidate.headline, candidate.professional_summary, *sorted(skills)] +
                       [f"{entry.title} {entry.description}" for entry in candidate.entries.filter(kind__in=["experience", "project"])])
    documents = tuple(job_text(job) for job in jobs)
    digest, vectorizer, matrix = corpus(documents)
    texts = cosine_similarity(vectorizer.transform([profile]), matrix)[0] if profile.strip() else [None] * len(jobs)
    semantic = embedding(f"candidate:{candidate.id}", profile) if settings.SEMANTIC_MODEL and profile.strip() else None
    semantic_id = f"{settings.SEMANTIC_MODEL}@{settings.SEMANTIC_REVISION}" if settings.SEMANTIC_MODEL else "disabled"
    version, _ = ModelVersion.objects.get_or_create(
        name="hybrid-" + hashlib.sha256(f"1:{digest}:{semantic_id}".encode()).hexdigest()[:20],
        defaults={"configuration": {"weights": WEIGHTS, "tfidf_corpus": digest, "semantic": semantic_id}})
    result = []
    for index, job in enumerate(jobs):
        requirements = list(job.requirements.all())
        weights = {item.skill.name: item.importance_weight * (2 if item.is_required else 1) for item in requirements}
        matched = sorted(skills.intersection(weights))
        missing = sorted(item.skill.name for item in requirements if item.is_required and item.skill.name not in skills)
        optional = sorted(item.skill.name for item in requirements if not item.is_required and item.skill.name not in skills)
        semantic_score = None
        if semantic is not None:
            job_vector = embedding(f"job:{job.id}", documents[index])
            if job_vector is not None:
                semantic_score = float(cosine_similarity([semantic], [job_vector])[0, 0])
        minimum = job.minimum_experience
        experience = candidate.years_of_experience
        parts = {"skills": sum(weights[name] for name in matched) / sum(weights.values()) if weights and skills else None,
                 "semantic": semantic_score, "text": float(texts[index]) if texts[index] is not None else None,
                 "experience": None if experience is None else
                     (1 if not minimum or job.employment_type == "internship" else min(experience / minimum, 1)),
                 "preferences": preferences(candidate, job)}
        score, coverage = weighted_score(parts)
        explanation = f"Your confirmed skills include {', '.join(matched)}." if matched else "No confirmed skills overlap with the listed requirements."
        if missing:
            explanation += f" The role lists {', '.join(missing)} as required."
        details = {"components": {key: round(max(value, 0) * 100, 1) if value is not None else None
                                  for key, value in parts.items()},
                   "coverage": coverage, "matched_skills": matched, "missing_required": missing,
                   "missing_preferred": optional, "explanation": explanation}
        result.append(JobRecommendation(candidate=candidate, job=job, score=score, details=details, model_version=version))
    return result


def open_jobs():
    return Job.objects.open().select_related("company", "category").prefetch_related("requirements__skill").order_by("id")


def refresh(candidate):
    from django.db import transaction
    with transaction.atomic():
        candidate = type(candidate).objects.select_for_update().get(pk=candidate.pk)
        results = compute(candidate, open_jobs())
        JobRecommendation.objects.filter(candidate=candidate).delete()
        JobRecommendation.objects.bulk_create(results, batch_size=500)
