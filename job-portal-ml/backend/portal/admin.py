from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.admin.sites import AdminSite
from .admin_mfa import verify_admin_code
from .models import (Application, AuditLog, Company, Job, JobCategory, JobReport, ModelVersion,
                     RecruiterProfile, Resume, Skill, User)


class PortalAdminLogin(AdminAuthenticationForm):
    code = forms.CharField(label="Administrator code", required=False, max_length=6)

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if user.role != "admin" or not verify_admin_code(user, self.cleaned_data.get("code")):
            raise forms.ValidationError("Enter a valid administrator authentication code.")


class PortalAdmin(AdminSite):
    login_form = PortalAdminLogin
    def has_permission(self, request):
        return request.user.is_active and request.user.is_superuser and request.user.role == "admin"


site = PortalAdmin(name="portal_admin")


@admin.register(User, site=site)
class Users(admin.ModelAdmin):
    list_display = ("email", "role", "is_active", "is_verified")
    search_fields = ("email",)
    fields = ("email", "first_name", "last_name", "role", "is_active", "is_verified")
    readonly_fields = ("email", "role")

    def has_add_permission(self, request):
        return False


@admin.register(Resume, site=site)
class ResumeStatus(admin.ModelAdmin):
    list_display = ("id", "processing_status", "created_at")
    fields = ("id", "processing_status", "processing_error", "created_at")
    readonly_fields = fields

    def has_add_permission(self, request):
        return False


for model in (Application, AuditLog, Company, Job, JobCategory, JobReport, ModelVersion, RecruiterProfile, Skill):
    site.register(model)
