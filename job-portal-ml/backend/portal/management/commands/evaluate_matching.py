import math
from django.core.management.base import BaseCommand, CommandError
from portal.models import CandidateProfile
from ml_engine.scoring import compute, open_jobs


class Command(BaseCommand):
    help = "Measure shared-skill retrieval on seeded candidate profiles."

    def handle(self, *args, **kwargs):
        jobs = list(open_jobs())
        if not jobs:
            raise CommandError("Seed the demo catalog before evaluating.")
        totals = {"precision@5": 0.0, "recall@10": 0.0, "ndcg@10": 0.0}
        evaluated = 0
        for i in range(12):
            email = f"candidate{i or ''}@workframe.test"
            candidate = CandidateProfile.objects.get(user__email=email)
            candidate_skills = set(candidate.skills.values_list("pk", flat=True))
            labels = [bool(candidate_skills & set(job.skills.values_list("pk", flat=True))) for job in jobs]
            relevant = sum(labels)
            if not relevant:
                continue
            ranked = sorted(compute(candidate, jobs), key=lambda item: (
                -(item.score if item.score is not None else -1), str(item.job_id)))
            ranked_labels = [bool(candidate_skills & set(item.job.skills.values_list("pk", flat=True)))
                             for item in ranked]
            totals["precision@5"] += sum(ranked_labels[:5]) / 5
            totals["recall@10"] += sum(ranked_labels[:10]) / relevant
            gain = sum(value / math.log2(rank + 2) for rank, value in enumerate(ranked_labels[:10]))
            ideal = sum(1 / math.log2(rank + 2) for rank in range(min(relevant, 10)))
            totals["ndcg@10"] += gain / ideal
            evaluated += 1
        if not evaluated:
            raise CommandError("No seeded candidate profiles share skills with the open jobs.")
        self.stdout.write(f"{evaluated} synthetic profiles, shared-skill relevance")
        for metric, score in totals.items():
            self.stdout.write(f"{metric}: {score / evaluated:.3f}")
