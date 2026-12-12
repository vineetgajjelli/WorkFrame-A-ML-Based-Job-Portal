from django.core.management.base import BaseCommand, CommandError

from portal.models import CandidateProfile
from portal.tasks import enqueue, refresh_matches


class Command(BaseCommand):
    help = "Dispatch recommendation refreshes for active candidates."

    def add_arguments(self, parser):
        parser.add_argument("--candidate", help="Refresh a single candidate by email.")

    def handle(self, *args, **options):
        profiles = CandidateProfile.objects.filter(user__is_active=True, user__is_verified=True)
        if options["candidate"]:
            profiles = profiles.filter(user__email__iexact=options["candidate"])
        dispatched = 0
        for identifier in profiles.values_list("pk", flat=True).iterator(chunk_size=100):
            if not enqueue(refresh_matches, str(identifier)):
                raise CommandError(f"Queue unavailable after dispatching {dispatched} tasks.")
            dispatched += 1
        self.stdout.write(f"Dispatched {dispatched} candidate refreshes.")
