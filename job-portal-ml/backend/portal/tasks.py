from celery import shared_task
from django.core.mail import send_mail
from django.db import OperationalError
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError
from django.conf import settings
import logging

from ml_engine.resume_parser import ResumeError, extract_text, parse_resume
from ml_engine.scoring import refresh
from .models import CandidateProfile, Job, Notification, Resume, Skill, User

logger = logging.getLogger(__name__)


def enqueue(task, *args):
    try:
        task.delay(*args)
    except BrokerError:
        logger.warning("Could not dispatch %s", task.name)
        return False
    return True


@shared_task(autoretry_for=(OSError,), retry_backoff=True, max_retries=3)
def send_notification_email(user_id, subject, body, optional=False):
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user and (not optional or user.email_notifications):
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email])


def notify(user, message):
    from django.db import transaction
    Notification.objects.create(user=user, message=message)
    transaction.on_commit(lambda: enqueue(send_notification_email, str(user.pk), "Workframe update",
                                           f"{message}\n\nManage email preferences at {settings.PUBLIC_URL}/dashboard", True))


@shared_task(autoretry_for=(OperationalError,), retry_backoff=True, max_retries=3)
def process_resume(resume_id):
    changed = Resume.objects.filter(pk=resume_id, processing_status="queued").update(processing_status="processing")
    if not changed:
        return
    resume = Resume.objects.select_related("candidate__user").get(pk=resume_id)
    try:
        with resume.file.open("rb") as file:
            text = extract_text(file.read(settings.MAX_RESUME_BYTES + 1), resume.original_filename)
        parsed = parse_resume(text, Skill.objects.all())
        Resume.objects.filter(pk=resume_id).update(extracted_text=text, parsed_data=parsed,
                                                 processing_status="completed", updated_at=timezone.now())
        notify(resume.candidate.user, "Your resume is ready to review.")
    except Exception as exc:
        error = str(exc) if isinstance(exc, ResumeError) else "The document could not be read."
        Resume.objects.filter(pk=resume_id).update(processing_status="failed", processing_error=error, updated_at=timezone.now())
        notify(resume.candidate.user, f"Resume processing failed. {error}")


@shared_task(autoretry_for=(OperationalError,), retry_backoff=True, max_retries=3)
def refresh_matches(candidate_id):
    candidate = CandidateProfile.objects.filter(pk=candidate_id).first()
    if candidate:
        refresh(candidate)


@shared_task
def expire_jobs():
    Job.objects.filter(status="published", application_deadline__lte=timezone.now()).update(status="expired")
