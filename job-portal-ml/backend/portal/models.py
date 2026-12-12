import uuid
from pathlib import Path
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from pgvector.django import VectorField


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **fields):
        user = self.model(email=email.strip().lower(), **fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **fields):
        return self.create_user(email, password, **fields, is_staff=True, is_superuser=True,
                                is_verified=True, role="admin")


class User(AbstractUser):
    username = None
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=12, choices=[(r, r.title()) for r in ("candidate", "recruiter", "admin")])
    is_verified = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    email_notifications = models.BooleanField(default=True)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Skill(models.Model):
    name = models.CharField(max_length=80, unique=True)
    aliases = models.JSONField(default=list, blank=True)
    category = models.CharField(max_length=80, blank=True)

    def __str__(self):
        return self.name


class CandidateProfile(Record):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="candidate")
    headline = models.CharField(max_length=160, blank=True)
    professional_summary = models.TextField(blank=True, max_length=8000)
    location = models.CharField(max_length=120, blank=True)
    years_of_experience = models.PositiveSmallIntegerField(null=True, blank=True)
    expected_salary = models.PositiveIntegerField(null=True, blank=True)
    preferred_currency = models.CharField(max_length=3, default="USD")
    preferred_job_type = models.CharField(max_length=30, blank=True)
    preferred_work_mode = models.CharField(max_length=30, blank=True)
    preferred_category = models.CharField(max_length=80, blank=True)
    preferred_locations = models.JSONField(default=list, blank=True)
    portfolio_url = models.URLField(blank=True)
    skills = models.ManyToManyField(Skill, blank=True, through="CandidateSkill")


class CandidateSkill(models.Model):
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE)
    source = models.CharField(max_length=20, default="manual")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["candidate", "skill"], name="unique_candidate_skill")]


class ProfileEntry(Record):
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE, related_name="entries")
    kind = models.CharField(max_length=16, choices=[(x, x.title()) for x in ("education", "experience", "certification", "project")])
    title = models.CharField(max_length=180)
    organization = models.CharField(max_length=180, blank=True)
    description = models.TextField(blank=True, max_length=5000)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)


class Company(Record):
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="companies")
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(max_length=8000)
    industry = models.CharField(max_length=80)
    company_size = models.CharField(max_length=40, blank=True)
    website = models.URLField(blank=True)
    location = models.CharField(max_length=120)
    color = models.CharField(max_length=20, default="violet")
    verified = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class RecruiterProfile(Record):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="recruiter")
    verification_status = models.CharField(max_length=12, default="pending")
    verification_information = models.TextField(blank=True, max_length=4000)
    designation = models.CharField(max_length=120, blank=True)


class JobCategory(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name


class JobQuery(models.QuerySet):
    def open(self):
        now = timezone.now()
        return self.filter(status="published", recruiter__is_active=True, published_at__lte=now,
                           application_deadline__gt=now).filter(
                               models.Q(company__verified=True) | models.Q(external_apply_url__gt=""))


class Job(Record):
    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="jobs")
    recruiter = models.ForeignKey(User, on_delete=models.CASCADE)
    category = models.ForeignKey(JobCategory, on_delete=models.PROTECT)
    title = models.CharField(max_length=160)
    description = models.TextField(max_length=12000)
    responsibilities = models.TextField(blank=True, max_length=8000)
    qualifications = models.TextField(blank=True, max_length=8000)
    location = models.CharField(max_length=120)
    work_mode = models.CharField(max_length=20, choices=[(x, x.title()) for x in
                                  ("remote", "hybrid", "on-site", "not specified")])
    employment_type = models.CharField(max_length=20, choices=[(x, x.title()) for x in
                                        ("full-time", "part-time", "contract", "internship", "not specified")])
    minimum_experience = models.PositiveSmallIntegerField(default=0)
    maximum_experience = models.PositiveSmallIntegerField(null=True, blank=True)
    minimum_salary = models.PositiveIntegerField(null=True, blank=True)
    maximum_salary = models.PositiveIntegerField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="USD")
    vacancies = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    application_deadline = models.DateTimeField()
    external_apply_url = models.URLField(blank=True)
    source_checked_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, default="draft", choices=[(x, x.title()) for x in
        ("draft", "pending review", "published", "paused", "closed", "expired", "rejected")])
    published_at = models.DateTimeField(null=True, blank=True)
    skills = models.ManyToManyField(Skill, through="JobSkill")
    objects = JobQuery.as_manager()

    class Meta:
        indexes = [
            models.Index(fields=["status", "application_deadline"]),
            models.Index(fields=["-published_at"]),
            GinIndex(SearchVector("title", weight="A", config="english") +
                     SearchVector("description", weight="C", config="english"), name="portal_job_search_gin"),
        ]

    def __str__(self):
        return self.title


class JobSkill(models.Model):
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="requirements")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE)
    is_required = models.BooleanField(default=True)
    importance_weight = models.FloatField(default=1, validators=[MinValueValidator(0.01)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["job", "skill"], name="unique_job_skill")]


def resume_path(instance, filename):
    return f"resumes/{instance.id}{Path(filename).suffix.lower()}"


class Resume(Record):
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE, related_name="resumes")
    file = models.FileField(upload_to=resume_path)
    original_filename = models.CharField(max_length=255)
    extracted_text = models.TextField(blank=True)
    parsed_data = models.JSONField(default=dict)
    confirmed = models.BooleanField(default=False)
    confirmed_skills = models.ManyToManyField(Skill, blank=True)
    processing_status = models.CharField(max_length=12, default="queued", db_index=True)
    processing_error = models.CharField(max_length=180, blank=True)
    content_hash = models.CharField(max_length=64)


class Application(Record):
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    resume = models.ForeignKey(Resume, null=True, on_delete=models.SET_NULL)
    cover_letter = models.TextField(blank=True, max_length=6000)
    match_score_at_application = models.FloatField(null=True)
    status = models.CharField(max_length=20, default="submitted")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["candidate", "job"], name="unique_job_application")]


class ApplicationStatusHistory(Record):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="history")
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=20)


class Interview(Record):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="interviews")
    scheduled_at = models.DateTimeField()
    details = models.CharField(max_length=600)


class SavedJob(Record):
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    job = models.ForeignKey(Job, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["candidate", "job"], name="unique_saved_job")]


class Notification(Record):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    message = models.CharField(max_length=300)
    read = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["user", "-created_at"])]


class JobReport(Record):
    reporter = models.ForeignKey(User, on_delete=models.CASCADE)
    job = models.ForeignKey(Job, on_delete=models.CASCADE)
    reason = models.CharField(max_length=500)
    resolved = models.BooleanField(default=False)


class AuditLog(Record):
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100)
    object_id = models.UUIDField()


class ModelVersion(models.Model):
    name = models.CharField(max_length=160, unique=True)
    configuration = models.JSONField(default=dict)


class TextEmbedding(Record):
    owner_key = models.CharField(max_length=100, unique=True)
    checksum = models.CharField(max_length=64)
    vector = VectorField(dimensions=384)


class JobRecommendation(Record):
    candidate = models.ForeignKey(CandidateProfile, on_delete=models.CASCADE)
    job = models.ForeignKey(Job, on_delete=models.CASCADE)
    score = models.FloatField(null=True)
    details = models.JSONField(default=dict)
    model_version = models.ForeignKey(ModelVersion, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["candidate", "job"], name="unique_recommendation")]
        indexes = [models.Index(fields=["candidate", "-score"])]
