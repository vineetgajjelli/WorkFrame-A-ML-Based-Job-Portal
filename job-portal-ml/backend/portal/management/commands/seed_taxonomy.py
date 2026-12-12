from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from portal.management.commands.seed_demo import ALIASES, EXTRA, ROLES
from portal.models import JobCategory, Skill


class Command(BaseCommand):
    help = "Initialize the curated skills and job categories without creating demo accounts."

    @transaction.atomic
    def handle(self, *args, **options):
        names = {name.strip() for name in EXTRA.replace("\n", "").split(",")}
        for _, label, skills, *_ in ROLES:
            names.update(skills.split(","))
            JobCategory.objects.get_or_create(slug=slugify(label), defaults={"name": label})
        for name in sorted(names):
            Skill.objects.get_or_create(name=name, defaults={"aliases": ALIASES.get(name, [])})
        self.stdout.write(self.style.SUCCESS(f"Initialized {len(names)} normalized skills."))
