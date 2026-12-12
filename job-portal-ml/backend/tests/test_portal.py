from datetime import timedelta
from io import BytesIO

import pymupdf
import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from docx import Document
from rest_framework.test import APIClient

from ml_engine.resume_parser import ResumeError, extract_skills, extract_text
from ml_engine.scoring import refresh, weighted_score
from portal.models import (ApplicationStatusHistory, CandidateProfile, Company, Job, JobCategory,
                           JobSkill, Notification, RecruiterProfile, Skill, User)

BASE = "/api/v1/"
PASSWORD = "safe-demo-password-4101"
pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def local_services(settings, tmp_path, monkeypatch):
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.MEDIA_ROOT = tmp_path / "private"
    settings.REQUIRE_MALWARE_SCANNER = False
    settings.MALWARE_SCANNER = ""
    settings.CLAMD_HOST = ""
    settings.SEMANTIC_MODEL = ""
    settings.SECURE_COOKIES = False
    monkeypatch.setenv("MODEL_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    cache.clear()
    monkeypatch.setattr("portal.tasks.enqueue", lambda task, *args: (task.apply(args=args, throw=True), True)[1])
    monkeypatch.setattr("portal.auth.enqueue", lambda task, *args: (task.apply(args=args, throw=True), True)[1])
    monkeypatch.setattr("portal.views.enqueue", lambda task, *args: (task.apply(args=args, throw=True), True)[1])


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def create_user(email, role):
    user = User.objects.create_user(email, PASSWORD, first_name=role.title(), role=role, is_verified=True,
                                     is_staff=role == "admin")
    if role == "candidate":
        CandidateProfile.objects.create(user=user)
    if role == "recruiter":
        RecruiterProfile.objects.create(user=user)
    return user


@pytest.fixture
def marketplace():
    candidate = create_user("one@example.org", "candidate")
    other_candidate = create_user("two@example.org", "candidate")
    recruiter = create_user("three@example.org", "recruiter")
    other_recruiter = create_user("four@example.org", "recruiter")
    admin = create_user("five@example.org", "admin")
    company = Company.objects.create(name="Demo Company", slug="demo", owner=recruiter, location="New York",
                                     description="Synthetic company", industry="Software", verified=True)
    recruiter.recruiter.verification_status = "approved"
    recruiter.recruiter.save()
    category = JobCategory.objects.create(name="Backend", slug="backend")
    skill = Skill.objects.create(name="PostgreSQL", aliases=["Postgres"])
    job = Job.objects.create(company=company, recruiter=recruiter, category=category, title="Database Engineer",
                             description="Work with PostgreSQL and transactional database services.", location="New York",
                             work_mode="remote", employment_type="full-time", minimum_experience=2,
                             application_deadline=timezone.now() + timedelta(days=1),
                             published_at=timezone.now(), status="published")
    JobSkill.objects.create(job=job, skill=skill)
    return candidate, other_candidate, recruiter, other_recruiter, admin, job, skill


def sample(fmt, content="Database Engineer\nPostgres and C++"):
    if fmt == "pdf":
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), content)
            return document.tobytes()
    document = Document()
    for line in content.splitlines():
        document.add_paragraph(line)
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def test_registration_verification_rotation_and_password_reset(mailoutbox):
    client = APIClient(enforce_csrf_checks=True)
    data = {"email":"new@example.org", "first_name":"New", "role":"candidate", "password":PASSWORD}
    assert client.post(BASE + "auth/register/", data, format="json").status_code == 403
    csrf = client.get(BASE + "auth/csrf/").json()
    headers = {"HTTP_X_CSRFTOKEN": csrf["csrfToken"]}
    assert client.post(BASE + "auth/register/", {**data, "role":"admin"}, format="json", **headers).status_code == 400
    assert client.post(BASE + "auth/register/", data, format="json", **headers).status_code == 201
    assert client.post(BASE + "auth/login/", data, format="json", **headers).status_code in (401, 403)
    token = mailoutbox[0].body.split("token=", 1)[1]
    assert client.post(BASE + "auth/verify-email/", {"token":token}, format="json", **headers).status_code == 200
    response = client.post(BASE + "auth/login/", data, format="json", **headers)
    assert response.status_code == 200
    first_cookie = response.cookies["workframe_refresh"]
    assert first_cookie["httponly"]
    assert client.post(BASE + "auth/token/refresh/", format="json", **headers).status_code == 200
    current = client.cookies["workframe_refresh"].value
    assert first_cookie.value != current
    client.cookies["workframe_refresh"] = first_cookie.value
    assert client.post(BASE + "auth/token/refresh/", format="json", **headers).status_code in (401, 403)
    cache.clear()
    assert client.post(BASE + "auth/forgot-password/", {"email":data["email"]}, format="json", **headers).status_code == 200
    reset = mailoutbox[-1].body.split("token=", 1)[1]
    replacement = {"token": reset, "password": "different-safe-pass-2206"}
    assert client.post(BASE + "auth/reset-password/", replacement, format="json", **headers).status_code == 200
    assert client.post(BASE + "auth/reset-password/", replacement, format="json", **headers).status_code == 400
    client.cookies["workframe_refresh"] = current
    assert client.post(BASE + "auth/token/refresh/", format="json", **headers).status_code in (401, 403)


def test_candidate_to_recruiter_workflow(marketplace):
    candidate, other_candidate, recruiter, other_recruiter, _, job, skill = marketplace
    seeker = client_for(candidate)
    assert seeker.patch(BASE + "candidates/me/", {"headline":"Database Engineer", "years_of_experience":3,
                         "preferred_work_mode":"remote"}, format="json").status_code == 200
    file = SimpleUploadedFile("resume.pdf", sample("pdf"), content_type="application/pdf")
    upload = seeker.post(BASE + "candidates/me/resumes/", {"file":file, "consent":True}, format="multipart")
    assert upload.status_code == 201
    assert upload.data["processing_status"] == "completed"
    assert upload.data["parsed_data"]["skills"][0]["name"] == "PostgreSQL"
    resume_id = upload.data["id"]
    assert client_for(other_candidate).get(BASE + f"resumes/{resume_id}/status/").status_code == 404
    assert client_for(other_recruiter).get(BASE + f"resumes/{resume_id}/download/").status_code == 404
    assert client_for(recruiter).get(BASE + f"resumes/{resume_id}/download/").status_code == 404
    assert seeker.patch(BASE + f"resumes/{resume_id}/", {"skill_ids":[skill.pk]}, format="json").status_code == 200
    match = seeker.get(BASE + f"jobs/{job.pk}/match/").data
    assert match["matched_skills"] == ["PostgreSQL"]
    assert match["components"]["skills"] == 100
    assert match["coverage"] == 75
    response = seeker.post(BASE + f"jobs/{job.pk}/apply/", {"resume_id":resume_id}, format="json")
    assert response.status_code == 201
    application_id = response.data["id"]
    assert seeker.post(BASE + f"jobs/{job.pk}/apply/", format="json").status_code == 400
    assert client_for(recruiter).get(BASE + f"resumes/{resume_id}/download/").status_code == 200
    assert client_for(other_recruiter).get(BASE + f"resumes/{resume_id}/download/").status_code == 404
    path = BASE + f"applications/{application_id}/status/"
    assert client_for(other_recruiter).patch(path, {"status":"shortlisted"}, format="json").status_code == 404
    assert seeker.patch(path, {"status":"shortlisted"}, format="json").status_code == 403
    assert client_for(recruiter).patch(path, {"status":"hired"}, format="json").status_code == 400
    assert client_for(recruiter).patch(path, {"status":"shortlisted"}, format="json").status_code == 200
    assert list(ApplicationStatusHistory.objects.filter(application_id=application_id).order_by("created_at")
                .values_list("status", flat=True)) == ["submitted", "shortlisted"]
    assert Notification.objects.filter(user=candidate, message__icontains="shortlisted").exists()
    assert seeker.post(BASE + f"applications/{application_id}/withdraw/").status_code == 200
    assert client_for(recruiter).get(BASE + f"resumes/{resume_id}/download/").status_code == 404


def test_job_ownership_verification_and_moderation(marketplace):
    candidate, _, recruiter, other_recruiter, admin, job, skill = marketplace
    other = client_for(other_recruiter)
    assert other.patch(BASE + f"jobs/{job.pk}/", {"title":"Changed"}, format="json").status_code == 404
    assert client_for(candidate).post(BASE + f"jobs/{job.pk}/close/").status_code == 403
    company = {"name":"Other Company", "location":"London", "industry":"Software", "description":"Fictional company"}
    assert other.put(BASE + "recruiters/company/", company, format="json").status_code == 200
    assert other.post(BASE + "recruiters/company/", {"information":"Fictional verification"}, format="json").status_code == 200
    listing = {"title":"Database Developer", "location":"London", "category":job.category_id, "description":"Use Postgres",
               "work_mode":"remote", "employment_type":"full-time", "application_deadline":job.application_deadline.isoformat(),
               "requirements":[{"skill":skill.pk}]}
    created = other.post(BASE + "jobs/", listing, format="json")
    assert created.status_code == 201
    identifier = created.data["id"]
    assert other.post(BASE + f"jobs/{identifier}/publish/").status_code == 403
    admin_client = client_for(admin)
    assert admin_client.post(BASE + f"admin/recruiters/{other_recruiter.recruiter.pk}/verify/",
                             {"approved":True}, format="json").status_code == 204
    assert other.post(BASE + f"jobs/{identifier}/publish/").status_code == 200
    assert APIClient().get(BASE + "jobs/?q=Database&location=London").data["count"] == 1
    assert admin_client.patch(BASE + f"admin/jobs/{identifier}/").status_code == 204
    assert APIClient().get(BASE + f"jobs/{identifier}/").status_code == 404


def test_official_external_jobs_are_visible_and_reject_internal_applications(marketplace):
    candidate, _, _, _, _, job, _ = marketplace
    job.company.verified = False
    job.company.save(update_fields=["verified"])
    job.external_apply_url = "https://careers.example.org/jobs/123"
    job.source_checked_on = timezone.localdate()
    job.save(update_fields=["external_apply_url", "source_checked_on"])

    public = APIClient()
    listing = public.get(BASE + "jobs/").data["results"][0]
    assert listing["external_apply_url"] == job.external_apply_url
    assert listing["source_checked_on"] == timezone.localdate().isoformat()
    assert public.get(BASE + "companies/").data["count"] == 1
    assert public.get(BASE + "catalog/").data["companies"] == 1
    assert client_for(candidate).post(BASE + f"jobs/{job.pk}/apply/", format="json").status_code == 400


@pytest.mark.parametrize("format", ["pdf","docx"])
def test_resume_parsers_preserve_technical_terms(format):
    for name, aliases in (("PostgreSQL", ["Postgres"]), ("C++", []), ("C", []), (".NET", [])):
        Skill.objects.create(name=name, aliases=aliases)
    text = extract_text(sample(format, "Postgres, C++ and .NET"), f"resume.{format}")
    assert {item["name"] for item in extract_skills(text, Skill.objects.all())} == {"PostgreSQL","C++",".NET"}


def test_reject_invalid_upload_and_empty_document(marketplace):
    candidate, *_ = marketplace
    invalid = SimpleUploadedFile("resume.pdf", b"not a pdf")
    assert client_for(candidate).post(BASE + "candidates/me/resumes/", {"file":invalid,"consent":True}, format="multipart").status_code == 400
    with pytest.raises(ResumeError, match="no readable text"):
        extract_text(sample("docx", ""), "empty.docx")


def test_expiry_and_stable_ranking(marketplace):
    candidate, _, _, _, _, job, skill = marketplace
    candidate.candidate.skills.add(skill)
    refresh(candidate.candidate)
    first = client_for(candidate).get(BASE + "recommendations/jobs/").data["results"][0]
    refresh(candidate.candidate)
    second = client_for(candidate).get(BASE + "recommendations/jobs/").data["results"][0]
    assert (first["score"], first["model_version"]) == (second["score"], second["model_version"])
    job.application_deadline = timezone.now() - timedelta(seconds=1)
    job.save()
    assert client_for(candidate).get(BASE + "recommendations/jobs/").data["count"] == 0
    assert APIClient().get(BASE + "jobs/").data["count"] == 0
    assert weighted_score({"skills":1,"semantic":None}) == (100.0,40)
    assert weighted_score({"skills":None}) == (None,0)


def test_saved_jobs_notifications_and_data_deletion(marketplace):
    candidate, other_candidate, _, _, _, job, _ = marketplace
    seeker = client_for(candidate)
    saved = seeker.post(BASE + "saved-jobs/", {"job_id":str(job.pk)}, format="json")
    assert saved.status_code == 201
    assert seeker.post(BASE + "saved-jobs/", {"job_id":str(job.pk)}, format="json").status_code == 200
    assert seeker.get(BASE + "saved-jobs/").data["count"] == 1
    assert client_for(other_candidate).delete(BASE + f"saved-jobs/{saved.data['id']}/").status_code == 404
    note = Notification.objects.create(user=candidate, message="Your saved job is still open.")
    assert client_for(other_candidate).patch(BASE + f"notifications/{note.pk}/read/").status_code == 404
    assert seeker.patch(BASE + f"notifications/{note.pk}/read/").data["read"] is True
    exported = seeker.get(BASE + "account/data/")
    assert exported.data["account"]["email"] == candidate.email
    assert str(exported.data["saved_jobs"][0]) == str(job.pk)
    assert seeker.delete(BASE + "account/data/", {"password":"invalid"}, format="json").status_code == 403
    assert seeker.delete(BASE + "account/data/", {"password":PASSWORD}, format="json").status_code == 204
    assert not User.objects.filter(email=candidate.email).exists()


def test_admin_mfa_code_is_single_use(marketplace, settings, monkeypatch):
    from portal.admin_mfa import verify_admin_code

    _, _, _, _, admin, _, _ = marketplace
    settings.DEMO_MODE = False
    monkeypatch.setenv("ADMIN_TOTP_SECRETS", '{"five@example.org":"GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"}')
    monkeypatch.setattr("portal.admin_mfa.time.time", lambda: 59)
    assert verify_admin_code(admin, "287082")
    assert not verify_admin_code(admin, "287082")
    assert not verify_admin_code(admin, "invalid")


def test_scanner_required_and_section_parsing(settings):
    from ml_engine.resume_parser import parse_resume

    text = "Alex Demo\nalex@example.test\nEducation\nExample University\nSkills\nPython"
    skill = Skill.objects.create(name="Python")
    parsed = parse_resume(text, [skill])
    assert parsed["contact"]["email"] == "alex@example.test"
    assert parsed["sections"] == {"education":"Example University", "skills":"Python"}
    assert parsed["skills"][0]["id"] == skill.pk
    settings.REQUIRE_MALWARE_SCANNER = True
    with pytest.raises(ResumeError, match="scanning is temporarily unavailable"):
        extract_text(sample("pdf"), "document.pdf")
