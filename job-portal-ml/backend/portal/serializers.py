from django.db import transaction
from django.utils.text import slugify
from rest_framework import serializers
from .models import (Application, ApplicationStatusHistory, CandidateProfile, Company, Interview, Job,
                     JobCategory, JobSkill, Notification, ProfileEntry, Resume, Skill)


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ("id", "name", "aliases", "category")


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ("id", "name", "slug", "description", "industry", "company_size", "website", "location", "color", "verified")
        read_only_fields = ("slug", "color", "verified")

    def create(self, validated_data):
        return Company.objects.create(slug=slugify(validated_data["name"])[:36] + "-" +
                                      str(validated_data["owner"].pk)[:12], **validated_data)


class JobCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = JobCategory
        fields = ("id", "name", "slug")


class RequirementSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="skill.name", read_only=True)

    class Meta:
        model = JobSkill
        fields = ("skill", "name", "is_required", "importance_weight")

    def validate_importance_weight(self, value):
        if not 0.01 <= value <= 100:
            raise serializers.ValidationError("Use a weight between 0.01 and 100.")
        return value


class JobSerializer(serializers.ModelSerializer):
    currency = serializers.RegexField(r"^[A-Za-z]{3}$", required=False)
    company = CompanySerializer(read_only=True)
    category_detail = JobCategorySerializer(source="category", read_only=True)
    requirements = RequirementSerializer(many=True, required=False)

    class Meta:
        model = Job
        fields = ("id", "company", "category", "category_detail", "title", "description", "responsibilities",
                  "qualifications", "location", "work_mode", "employment_type", "minimum_experience", "maximum_experience",
                  "minimum_salary", "maximum_salary", "currency", "vacancies", "status", "published_at",
                  "application_deadline", "external_apply_url", "source_checked_on", "created_at", "requirements")
        read_only_fields = ("status", "published_at", "external_apply_url", "source_checked_on", "created_at")

    def validate(self, data):
        if "currency" in data:
            data["currency"] = data["currency"].upper()
        for name in ("salary", "experience"):
            lower = data.get(f"minimum_{name}", getattr(self.instance, f"minimum_{name}", None))
            upper = data.get(f"maximum_{name}", getattr(self.instance, f"maximum_{name}", None))
            if lower is not None and upper is not None and lower > upper:
                raise serializers.ValidationError(f"Minimum {name} must not exceed maximum {name}.")
        requirements = data.get("requirements", [])
        if len(requirements) > 50 or len({item["skill"].pk for item in requirements}) != len(requirements):
            raise serializers.ValidationError("Provide up to 50 distinct skills.")
        return data

    @transaction.atomic
    def create(self, validated_data):
        requirements = validated_data.pop("requirements", [])
        job = super().create(validated_data)
        JobSkill.objects.bulk_create([JobSkill(job=job, **item) for item in requirements])
        return job

    @transaction.atomic
    def update(self, instance, validated_data):
        requirements = validated_data.pop("requirements", None)
        job = super().update(instance, validated_data)
        if requirements is not None:
            job.requirements.all().delete()
            JobSkill.objects.bulk_create([JobSkill(job=job, **item) for item in requirements])
        return job


class EntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfileEntry
        exclude = ("candidate",)

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and start > end:
            raise serializers.ValidationError("End date must be on or after the start date.")
        return attrs


class CandidateSerializer(serializers.ModelSerializer):
    skills = SkillSerializer(read_only=True, many=True)
    skill_ids = serializers.PrimaryKeyRelatedField(source="skills", queryset=Skill.objects.all(), many=True, write_only=True, required=False)
    entries = EntrySerializer(many=True, read_only=True)
    preferred_locations = serializers.ListField(child=serializers.CharField(max_length=120), max_length=12, required=False)
    profile_completion = serializers.SerializerMethodField()

    class Meta:
        model = CandidateProfile
        exclude = ("user",)

    def get_profile_completion(self, candidate):
        fields = [candidate.headline, candidate.professional_summary, candidate.location, candidate.skills.exists(),
                  candidate.resumes.filter(confirmed=True).exists()]
        return 20 * sum(map(bool, fields))


class ResumeSerializer(serializers.ModelSerializer):
    confirmed_skills = SkillSerializer(many=True, read_only=True)

    class Meta:
        model = Resume
        fields = ("id", "original_filename", "parsed_data", "confirmed", "confirmed_skills", "processing_status",
                  "processing_error", "created_at")


class InterviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Interview
        fields = ("id", "scheduled_at", "details")


class HistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ApplicationStatusHistory
        fields = ("status", "created_at")


class ApplicationSerializer(serializers.ModelSerializer):
    job = JobSerializer(read_only=True)
    candidate_name = serializers.CharField(source="candidate.user.get_full_name", read_only=True)
    candidate_headline = serializers.CharField(source="candidate.headline", read_only=True)
    resume_id = serializers.UUIDField(read_only=True, allow_null=True)
    history = HistorySerializer(many=True, read_only=True)
    interviews = InterviewSerializer(many=True, read_only=True)

    class Meta:
        model = Application
        fields = ("id", "job", "candidate_name", "candidate_headline", "resume_id", "cover_letter",
                  "match_score_at_application", "status", "created_at", "updated_at", "history", "interviews")


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ("id", "message", "read", "created_at")
