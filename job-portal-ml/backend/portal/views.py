from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Count, F, Q
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import permissions, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from ml_engine.resume_parser import ResumeError, validate_upload
from ml_engine.scoring import open_jobs
from .auth import user_data
from .models import (Application, AuditLog, CandidateProfile, Company, Job, JobCategory, JobRecommendation,
                     JobReport, Notification, ProfileEntry, RecruiterProfile, Resume, SavedJob, Skill, TextEmbedding, User)
from .serializers import (ApplicationSerializer, CandidateSerializer, CompanySerializer, EntrySerializer,
                          InterviewSerializer, JobCategorySerializer, JobSerializer, NotificationSerializer,
                          ResumeSerializer, SkillSerializer)
from .services import apply, transition
from .tasks import enqueue, notify, process_resume, refresh_matches, send_notification_email


def require(user, role):
    if not user.is_authenticated or user.role != role or (role == "admin" and not user.is_staff):
        raise PermissionDenied("This action is unavailable for your account.")


def page(request, items, serialize):
    pagination = PageNumberPagination()
    pagination.page_size = 12
    results = pagination.paginate_queryset(items, request)
    return pagination.get_paginated_response([serialize(item) for item in results])


class Jobs(viewsets.ModelViewSet):
    serializer_class = JobSerializer
    lookup_value_converter = "uuid"

    def get_permissions(self):
        return [permissions.AllowAny()] if self.action in ("list", "retrieve") else [permissions.IsAuthenticated()]

    def get_queryset(self):
        if self.action == "list":
            jobs = open_jobs()
            text = self.request.query_params.get("q", "").strip()[:180]
            filters = self.request.query_params
            if text:
                vector = (SearchVector("title", weight="A", config="english") +
                          SearchVector("description", weight="C", config="english"))
                query = SearchQuery(text, search_type="websearch", config="english")
                jobs = jobs.alias(search_vector=vector).annotate(rank=SearchRank(vector, query)).filter(
                    Q(search_vector=query) | Q(company__name__icontains=text) | Q(skills__name__icontains=text) |
                    Q(title__icontains=text)).distinct()
            for field in ("work_mode", "employment_type", "company_id"):
                if filters.get(field):
                    value = filters[field]
                    if field == "company_id":
                        value = serializers.UUIDField().run_validation(value)
                    jobs = jobs.filter(**{field: value})
            if filters.get("category"):
                jobs = jobs.filter(category__slug=filters["category"])
            if filters.get("location"):
                jobs = jobs.filter(location__icontains=filters["location"][:120])
            for param, lookup in (("min_salary", "maximum_salary__gte"), ("max_salary", "minimum_salary__lte"),
                                  ("experience", "minimum_experience__lte")):
                if filters.get(param):
                    jobs = jobs.filter(**{lookup: serializers.IntegerField(min_value=0).run_validation(filters[param])})
            if filters.get("posted_after"):
                posted = parse_datetime(filters["posted_after"])
                if not posted:
                    raise ValidationError("Use an ISO-8601 timestamp for posted_after.")
                jobs = jobs.filter(published_at__gte=posted)
            order = filters.get("sort")
            if order == "match":
                require(self.request.user, "candidate")
                from django.db.models import OuterRef, Subquery
                score = JobRecommendation.objects.filter(candidate=self.request.user.candidate, job=OuterRef("pk")).values("score")
                return jobs.annotate(match_score=Subquery(score)).order_by(F("match_score").desc(nulls_last=True), "-published_at", "pk")
            if order == "salary":
                return jobs.order_by(F("maximum_salary").desc(nulls_last=True), "-published_at", "pk")
            return jobs.order_by(*(["-rank"] if text and order != "recent" else []), "-published_at", "pk")
        if self.action == "retrieve":
            jobs = Job.objects.select_related("company", "category").prefetch_related("requirements__skill")
            user = self.request.user
            condition = Q(pk__in=Job.objects.open().values("pk"))
            if user.is_authenticated and user.role == "recruiter":
                condition |= Q(recruiter=user)
            return jobs.filter(condition)
        require(self.request.user, "recruiter")
        return Job.objects.filter(recruiter=self.request.user).select_related("company", "category").prefetch_related("requirements__skill")

    def perform_create(self, serializer):
        require(self.request.user, "recruiter")
        company = Company.objects.filter(owner=self.request.user).first()
        if not company:
            raise ValidationError("Create a company profile first.")
        serializer.save(company=company, recruiter=self.request.user)

    def perform_destroy(self, job):
        if job.status != "draft" or job.applications.exists():
            raise ValidationError("Only draft jobs can be deleted.")
        TextEmbedding.objects.filter(owner_key=f"job:{job.pk}").delete()
        job.delete()

    def perform_update(self, serializer):
        serializer.save()
        JobRecommendation.objects.filter(job=serializer.instance).delete()

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        with transaction.atomic():
            job = get_object_or_404(self.get_queryset().select_for_update(of=("self",)), pk=pk)
            if not job.company.verified or not RecruiterProfile.objects.filter(user=request.user, verification_status="approved").exists():
                raise PermissionDenied("Your company and recruiter account must be approved first.")
            if job.status not in ("draft", "paused", "closed", "expired", "pending review"):
                raise ValidationError("This posting cannot be published.")
            if job.application_deadline <= timezone.now():
                raise ValidationError("Set a future application deadline.")
            job.status = "published"
            job.published_at = timezone.now()
            job.save(update_fields=["status", "published_at", "updated_at"])
        return Response(self.get_serializer(job).data)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        job = self.get_object()
        if job.status != "published":
            raise ValidationError("Only published jobs can be closed.")
        job.status = "closed"
        job.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(job).data)


class Companies(viewsets.ReadOnlyModelViewSet):
    queryset = Company.objects.filter(owner__is_active=True).filter(
        Q(verified=True) | Q(jobs__external_apply_url__gt="")).distinct().order_by("name")
    permission_classes = [permissions.AllowAny]
    serializer_class = CompanySerializer
    lookup_value_converter = "uuid"


class CompanyMe(APIView):
    def get(self, request):
        require(request.user, "recruiter")
        company = Company.objects.filter(owner=request.user).first()
        return Response({"company": CompanySerializer(company).data if company else None,
                         "verification_status": request.user.recruiter.verification_status})

    @transaction.atomic
    def put(self, request):
        require(request.user, "recruiter")
        profile = RecruiterProfile.objects.select_for_update().get(user=request.user)
        company = Company.objects.filter(owner=request.user).first()
        serializer = CompanySerializer(company, data=request.data)
        serializer.is_valid(raise_exception=True)
        if not company or (company and (company.name != serializer.validated_data["name"] or
                                        company.website != serializer.validated_data.get("website", ""))):
            profile.verification_status = "pending"
            profile.save(update_fields=["verification_status"])
            serializer.save(owner=request.user, verified=False)
        else:
            serializer.save(owner=request.user)
        return self.get(request)

    def post(self, request):
        require(request.user, "recruiter")
        if not Company.objects.filter(owner=request.user).exists():
            raise ValidationError("Create a company first.")
        profile = request.user.recruiter
        profile.verification_information = serializers.CharField(max_length=4000).run_validation(request.data.get("information"))
        if profile.verification_status != "approved":
            profile.verification_status = "pending"
        profile.save(update_fields=["verification_information", "verification_status"])
        return self.get(request)


class Catalog(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        jobs = Job.objects.open()
        categories = JobCategory.objects.annotate(job_count=Count("job", filter=Q(job__in=jobs))).filter(
            job_count__gt=0).order_by("name")
        return Response({"categories": [{**JobCategorySerializer(c).data, "job_count": c.job_count} for c in categories],
                         "open_jobs": jobs.count(), "companies": Company.objects.filter(owner__is_active=True).filter(
                             Q(verified=True) | Q(jobs__external_apply_url__gt="")).distinct().count()})


class Skills(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response(SkillSerializer(Skill.objects.filter(name__icontains=request.query_params.get("q", "")[:80])
                                        .order_by("name")[:200], many=True).data)


def candidate_updated(candidate):
    JobRecommendation.objects.filter(candidate=candidate).delete()
    transaction.on_commit(lambda: enqueue(refresh_matches, str(candidate.pk)))


class Candidate(APIView):
    def get(self, request):
        require(request.user, "candidate")
        return Response(CandidateSerializer(request.user.candidate).data)

    @transaction.atomic
    def patch(self, request):
        require(request.user, "candidate")
        candidate = CandidateProfile.objects.select_for_update().get(user=request.user)
        form = CandidateSerializer(candidate, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        form.save()
        candidate_updated(candidate)
        return Response(form.data)


class CandidateSkills(Candidate):
    def get(self, request):
        require(request.user, "candidate")
        return Response(SkillSerializer(request.user.candidate.skills.order_by("name"), many=True).data)

    def post(self, request):
        require(request.user, "candidate")
        field = serializers.PrimaryKeyRelatedField(queryset=Skill.objects.all(), many=True)
        request.user.candidate.skills.add(*field.run_validation(request.data.get("skill_ids")))
        candidate_updated(request.user.candidate)
        return self.get(request)


class Entries(viewsets.ModelViewSet):
    serializer_class = EntrySerializer
    lookup_value_converter = "uuid"

    def get_queryset(self):
        require(self.request.user, "candidate")
        return self.request.user.candidate.entries.order_by("-created_at")

    def perform_create(self, serializer):
        require(self.request.user, "candidate")
        serializer.save(candidate=self.request.user.candidate)
        candidate_updated(self.request.user.candidate)

    def perform_update(self, serializer):
        serializer.save()
        candidate_updated(self.request.user.candidate)

    def perform_destroy(self, instance):
        instance.delete()
        candidate_updated(self.request.user.candidate)


class Resumes(APIView):
    def get(self, request):
        require(request.user, "candidate")
        return page(request, request.user.candidate.resumes.order_by("-created_at"), lambda r: ResumeSerializer(r).data)

    def post(self, request):
        require(request.user, "candidate")
        consent = serializers.BooleanField().run_validation(request.data.get("consent"))
        if not consent:
            raise ValidationError("Consent is required to process your resume.")
        file = serializers.FileField().run_validation(request.FILES.get("file"))
        try:
            digest = validate_upload(file)
        except ResumeError as exc:
            raise ValidationError({"file": str(exc)}) from exc
        resume = Resume.objects.create(candidate=request.user.candidate, file=file,
                                       original_filename=file.name, content_hash=digest)
        if not enqueue(process_resume, str(resume.pk)):
            resume.processing_status = "failed"
            resume.processing_error = "Processing is temporarily unavailable. Please upload again."
            resume.save(update_fields=["processing_status", "processing_error"])
        resume.refresh_from_db()
        return Response(ResumeSerializer(resume).data, status=201)


class ResumeDetail(APIView):
    def own(self, request, pk):
        require(request.user, "candidate")
        return get_object_or_404(Resume, pk=pk, candidate=request.user.candidate)

    def get(self, request, pk):
        return Response(ResumeSerializer(self.own(request, pk)).data)

    @transaction.atomic
    def patch(self, request, pk):
        resume = self.own(request, pk)
        if resume.processing_status != "completed":
            raise ValidationError("Wait for resume processing to finish.")
        field = serializers.PrimaryKeyRelatedField(queryset=Skill.objects.all(), many=True)
        skills = field.run_validation(request.data.get("skill_ids"))
        resume.confirmed_skills.set(skills)
        resume.confirmed = True
        resume.save(update_fields=["confirmed"])
        candidate_updated(resume.candidate)
        return Response(ResumeSerializer(resume).data)

    @transaction.atomic
    def delete(self, request, pk):
        resume = self.own(request, pk)
        file = resume.file
        resume.delete()
        transaction.on_commit(lambda: file.delete(save=False))
        candidate_updated(request.user.candidate)
        return Response(status=204)


class ResumeDownload(APIView):
    def get(self, request, pk):
        if request.user.role == "candidate":
            resumes = Resume.objects.filter(candidate=request.user.candidate)
        elif request.user.role == "recruiter":
            resumes = Resume.objects.filter(pk__in=Application.objects.filter(job__recruiter=request.user).exclude(
                status="withdrawn").values("resume_id"), confirmed=True)
        else:
            raise PermissionDenied()
        resume = get_object_or_404(resumes.distinct(), pk=pk, processing_status="completed")
        return FileResponse(resume.file.open("rb"), as_attachment=True, filename=resume.original_filename,
                            content_type="application/octet-stream", headers={"Cache-Control": "private, no-store"})


def recommendations(user):
    require(user, "candidate")
    return JobRecommendation.objects.filter(candidate=user.candidate, job__in=Job.objects.open()).select_related(
        "job__company", "job__category", "model_version").prefetch_related("job__requirements__skill")


def recommendation_data(item):
    score = item.score
    grade = next((label for minimum, label in [(85, "Excellent"), (70, "Strong"), (50, "Moderate"), (0, "Limited")]
                  if score is not None and score >= minimum), None)
    return {"job": JobSerializer(item.job).data, "score": score, "grade": grade, "model_version": item.model_version.name,
            "generated_at": item.created_at, **item.details}


class Recommendations(APIView):
    def get(self, request, pk=None):
        items = recommendations(request.user)
        if pk:
            return Response(recommendation_data(get_object_or_404(items, job_id=pk)))
        return page(request, items.order_by(F("score").desc(nulls_last=True), "job_id"), recommendation_data)

    def post(self, request):
        require(request.user, "candidate")
        if not enqueue(refresh_matches, str(request.user.candidate.pk)):
            return Response({"detail": "Recommendation processing is temporarily unavailable."}, status=503)
        return Response({"message": "Recommendation refresh requested."}, status=202)


class Apply(APIView):
    def post(self, request, pk):
        require(request.user, "candidate")
        candidate = request.user.candidate
        resume = None
        if request.data.get("resume_id"):
            identifier = serializers.UUIDField().run_validation(request.data["resume_id"])
            resume = get_object_or_404(Resume, pk=identifier, candidate=candidate, confirmed=True, processing_status="completed")
        cover = serializers.CharField(max_length=6000, allow_blank=True).run_validation(request.data.get("cover_letter", ""))
        return Response(ApplicationSerializer(apply(candidate, pk, resume, cover)).data, status=201)


def applications_for(user):
    applications = Application.objects.select_related("job__company", "job__category", "candidate__user").prefetch_related(
        "job__requirements__skill", "history", "interviews").order_by("-created_at")
    if user.role == "candidate":
        return applications.filter(candidate__user=user)
    require(user, "recruiter")
    return applications.filter(job__recruiter=user)


class Applications(APIView):
    def get(self, request, pk=None, job_id=None):
        applications = applications_for(request.user)
        if pk:
            return Response(ApplicationSerializer(get_object_or_404(applications, pk=pk)).data)
        if job_id:
            require(request.user, "recruiter")
            get_object_or_404(Job, recruiter=request.user, pk=job_id)
            applications = applications.filter(job_id=job_id)
        if request.query_params.get("status"):
            applications = applications.filter(status=request.query_params["status"])
        if request.query_params.get("sort") == "match":
            applications = applications.order_by(F("match_score_at_application").desc(nulls_last=True), "-created_at")
        return page(request, applications, lambda item: ApplicationSerializer(item).data)

    def patch(self, request, pk):
        require(request.user, "recruiter")
        status = serializers.ChoiceField(choices=["reviewed", "shortlisted", "interview", "offer", "hired", "rejected"]).run_validation(
            request.data.get("status"))
        interview = None
        if status == "interview":
            form = InterviewSerializer(data=request.data.get("interview"))
            form.is_valid(raise_exception=True)
            interview = form.validated_data
        item = transition(applications_for(request.user), pk, request.user, status, interview)
        item.refresh_from_db()
        return Response(ApplicationSerializer(item).data)

    def post(self, request, pk):
        require(request.user, "candidate")
        item = transition(applications_for(request.user), pk, request.user, "withdrawn")
        item.refresh_from_db()
        return Response(ApplicationSerializer(item).data)


class SavedJobs(APIView):
    def get(self, request):
        require(request.user, "candidate")
        saved = SavedJob.objects.filter(candidate=request.user.candidate, job__in=Job.objects.open()).select_related(
            "job__company", "job__category").prefetch_related("job__requirements__skill").order_by("-created_at")
        return page(request, saved, lambda s: {"id": s.pk, "job": JobSerializer(s.job).data})

    def post(self, request):
        require(request.user, "candidate")
        job_id = serializers.UUIDField().run_validation(request.data.get("job_id"))
        job = get_object_or_404(Job.objects.open(), pk=job_id)
        saved, created = SavedJob.objects.get_or_create(candidate=request.user.candidate, job=job)
        return Response({"id": saved.pk, "job": JobSerializer(job).data}, status=201 if created else 200)

    def delete(self, request, pk):
        require(request.user, "candidate")
        get_object_or_404(SavedJob, candidate=request.user.candidate, pk=pk).delete()
        return Response(status=204)


class Notifications(APIView):
    def get(self, request):
        return page(request, Notification.objects.filter(user=request.user).order_by("-created_at"),
                    lambda n: NotificationSerializer(n).data)

    def patch(self, request, pk):
        item = get_object_or_404(Notification, user=request.user, pk=pk)
        item.read = True
        item.save(update_fields=["read"])
        return Response(NotificationSerializer(item).data)

    def post(self, request):
        Notification.objects.filter(user=request.user, read=False).update(read=True)
        return Response(status=204)


class RoleDashboard(APIView):
    role = None

    def get(self, request):
        require(request.user, self.role)
        if self.role == "admin":
            return Response({"users": User.objects.count(), "recruiters": User.objects.filter(role="recruiter").count(),
                             "companies": Company.objects.count(), "active_jobs": Job.objects.open().count(),
                             "applications": Application.objects.count(),
                             "categories": list(Job.objects.open().values(label=F("category__name")).annotate(total=Count("id"))),
                             "resume_tasks": list(Resume.objects.values(label=F("processing_status")).annotate(total=Count("id")))})
        stats = applications_for(request.user).order_by().values(label=F("status")).annotate(total=Count("id"))
        return Response({"active_jobs": Job.objects.open().filter(recruiter=request.user).count(),
                         "applications": sum(row["total"] for row in stats), "statuses": list(stats),
                         "interviews": applications_for(request.user).filter(interviews__isnull=False).distinct().count()})


class RecruiterJobs(APIView):
    def get(self, request):
        require(request.user, "recruiter")
        jobs = Job.objects.filter(recruiter=request.user).select_related("company", "category").prefetch_related(
            "requirements__skill").order_by("-created_at")
        return page(request, jobs, lambda job: JobSerializer(job).data)


class Administration(APIView):
    section = None

    def get(self, request):
        require(request.user, "admin")
        if self.section == "users":
            return page(request, User.objects.order_by("-date_joined"), lambda user: {**user_data(user),
                        "active": user.is_active, "verified": user.is_verified})
        if self.section == "recruiters":
            profiles = RecruiterProfile.objects.filter(verification_status="pending", user__companies__isnull=False,
                user__is_active=True).select_related("user").order_by("created_at").distinct()
            return page(request, profiles, lambda p: {"id": p.pk, "email": p.user.email,
                "company": p.user.companies.order_by("created_at").first().name, "information": p.verification_information})
        if self.section == "reports":
            reports = JobReport.objects.filter(resolved=False).select_related("job").order_by("-created_at")
            return page(request, reports, lambda r: {"id": r.pk, "job_id": r.job_id, "title": r.job.title, "reason": r.reason})
        return page(request, Job.objects.select_related("company", "category").prefetch_related("requirements__skill")
                    .order_by("-created_at"), lambda j: JobSerializer(j).data)

    @transaction.atomic
    def patch(self, request, pk):
        require(request.user, "admin")
        if self.section == "users":
            target = get_object_or_404(User.objects.exclude(role="admin").select_for_update(), pk=pk)
            target.is_active = serializers.BooleanField().run_validation(request.data.get("active"))
            target.save(update_fields=["is_active"])
            action_name = "user.reactivated" if target.is_active else "user.suspended"
        elif self.section == "reports":
            target = get_object_or_404(JobReport, pk=pk)
            target.resolved = True
            target.save(update_fields=["resolved"])
            action_name = "report.resolved"
        else:
            target = get_object_or_404(Job.objects.select_for_update(), pk=pk)
            target.status = "rejected"
            target.save(update_fields=["status"])
            action_name = "job.rejected"
        AuditLog.objects.create(actor=request.user, action=action_name, object_id=target.pk)
        return Response(status=204)

    @transaction.atomic
    def post(self, request, pk):
        require(request.user, "admin")
        if self.section != "recruiters":
            raise PermissionDenied()
        approved = serializers.BooleanField().run_validation(request.data.get("approved"))
        profile = get_object_or_404(RecruiterProfile.objects.select_for_update(), pk=pk)
        company = Company.objects.select_for_update().filter(owner=profile.user).order_by("created_at").first()
        if not company:
            raise ValidationError("This recruiter has no company profile.")
        company.verified = approved
        company.save(update_fields=["verified"])
        profile.verification_status = "approved" if approved else "rejected"
        profile.save(update_fields=["verification_status"])
        AuditLog.objects.create(actor=request.user, action=f"recruiter.{profile.verification_status}", object_id=profile.pk)
        notify(profile.user, f"Your recruiter verification was {profile.verification_status}.")
        return Response(status=204)


class Report(APIView):
    def post(self, request, pk):
        job = get_object_or_404(Job.objects.open(), pk=pk)
        reason = serializers.CharField(max_length=500).run_validation(request.data.get("reason"))
        JobReport.objects.create(job=job, reporter=request.user, reason=reason)
        return Response(status=201)


class Privacy(APIView):
    def get(self, request):
        user = request.user
        result = {"account": user_data(user)}
        if user.role == "candidate":
            result.update(profile=CandidateSerializer(user.candidate).data,
                          resumes=ResumeSerializer(user.candidate.resumes.all(), many=True).data,
                          applications=ApplicationSerializer(applications_for(user), many=True).data,
                          saved_jobs=list(SavedJob.objects.filter(candidate=user.candidate).values_list("job_id", flat=True)))
        elif user.role == "recruiter":
            result["company"] = CompanySerializer(Company.objects.filter(owner=user).first()).data
        result["notifications"] = NotificationSerializer(Notification.objects.filter(user=user), many=True).data
        return Response(result, headers={"Content-Disposition": 'attachment; filename="workframe-data.json"',
                                         "Cache-Control": "private, no-store"})

    @transaction.atomic
    def delete(self, request):
        user = request.user
        if user.role == "admin" or not user.check_password(str(request.data.get("password", ""))):
            raise PermissionDenied("Confirm account deletion with your password.")
        if user.role == "candidate":
            files = [resume.file for resume in user.candidate.resumes.all()]
            TextEmbedding.objects.filter(owner_key=f"candidate:{user.candidate.pk}").delete()
            transaction.on_commit(lambda: [file.delete(save=False) for file in files])
        elif user.role == "recruiter":
            keys = [f"job:{identifier}" for identifier in Job.objects.filter(recruiter=user).values_list("pk", flat=True)]
            TextEmbedding.objects.filter(owner_key__in=keys).delete()
        user.delete()
        return Response(status=204)


class Contact(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        from django.core.mail import send_mail
        email = serializers.EmailField().run_validation(request.data.get("email"))
        message = serializers.CharField(max_length=3000).run_validation(request.data.get("message"))
        send_mail("Workframe contact form", f"From {email}\n\n{message}", settings.DEFAULT_FROM_EMAIL,
                  [settings.DEFAULT_FROM_EMAIL])
        return Response({"message": "Your message was sent."})


def live(request):
    return JsonResponse({"status": "ok"})


def ready(request):
    status = {}
    for name, probe in (("database", connection.ensure_connection), ("cache", lambda: cache.get("readiness"))):
        try:
            probe()
            status[name] = "ok"
        except Exception:
            status[name] = "unavailable"
    return JsonResponse(status, status=200 if all(value == "ok" for value in status.values()) else 503)
