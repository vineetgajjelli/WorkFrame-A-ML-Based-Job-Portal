from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import Application, ApplicationStatusHistory, Interview, Job, JobRecommendation
from .tasks import notify

TRANSITIONS = {
    "submitted": {"reviewed", "shortlisted", "rejected"},
    "reviewed": {"shortlisted", "rejected"},
    "shortlisted": {"interview", "rejected"},
    "interview": {"offer", "rejected"},
    "offer": {"hired", "rejected"},
}


@transaction.atomic
def apply(candidate, job_id, resume, cover_letter):
    job = get_object_or_404(Job.objects.open().select_for_update(of=("self",)), pk=job_id)
    if job.external_apply_url:
        raise ValidationError("This listing accepts applications on the employer's website.")
    if Application.objects.filter(candidate=candidate, job=job).exists():
        raise ValidationError("You already applied to this job.")
    score = JobRecommendation.objects.filter(candidate=candidate, job=job).values_list("score", flat=True).first()
    application = Application.objects.create(candidate=candidate, job=job, resume=resume,
                                             cover_letter=cover_letter, match_score_at_application=score)
    ApplicationStatusHistory.objects.create(application=application, actor=candidate.user, status="submitted")
    notify(candidate.user, f"Application submitted for {job.title}.")
    notify(job.recruiter, f"You received an application for {job.title}.")
    return application


@transaction.atomic
def transition(queryset, pk, actor, status, interview=None):
    application = get_object_or_404(queryset.select_for_update(of=("self",)), pk=pk)
    if status == "withdrawn":
        if application.status not in TRANSITIONS:
            raise ValidationError("You cannot withdraw at this stage.")
        recipient = application.job.recruiter
    else:
        if status not in TRANSITIONS.get(application.status, set()):
            raise ValidationError("This status change is unavailable.")
        recipient = application.candidate.user
    if status == "interview":
        if not interview or interview["scheduled_at"] <= timezone.now():
            raise ValidationError("Schedule an interview in the future.")
        Interview.objects.create(application=application, **interview)
    application.status = status
    application.save(update_fields=["status", "updated_at"])
    ApplicationStatusHistory.objects.create(application=application, actor=actor, status=status)
    notify(recipient, f"{application.job.title}: application {status}.")
    return application
