from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import SimpleRouter
from portal import views as v
from portal.admin import site
from portal.auth import Auth, Me, csrf

router = SimpleRouter(use_regex_path=False)
router.register("jobs", v.Jobs, basename="job")
router.register("companies", v.Companies, basename="company")
router.register("candidates/me/entries", v.Entries, basename="entry")

def endpoint(view, *methods, **options):
    return view.as_view(http_method_names=[*methods, "options"], **options)


api = [
    path("auth/csrf/", csrf),
    path("auth/me/", Me.as_view()),
    path("auth/token/refresh/", Auth.as_view(action="refresh")),
    *[path(f"auth/{name}/", Auth.as_view(action=name)) for name in
      ("register", "login", "logout", "verify-email", "forgot-password", "reset-password")],
    path("catalog/", v.Catalog.as_view()),
    path("skills/", v.Skills.as_view()),
    path("contact/", v.Contact.as_view()),
    path("candidates/me/", v.Candidate.as_view()),
    path("candidates/me/skills/", v.CandidateSkills.as_view()),
    path("candidates/me/resumes/", v.Resumes.as_view()),
    path("resumes/<uuid:pk>/status/", endpoint(v.ResumeDetail, "get")),
    path("resumes/<uuid:pk>/", endpoint(v.ResumeDetail, "patch", "delete")),
    path("resumes/<uuid:pk>/download/", v.ResumeDownload.as_view()),
    path("recommendations/jobs/", endpoint(v.Recommendations, "get")),
    path("recommendations/jobs/<uuid:pk>/", endpoint(v.Recommendations, "get")),
    path("recommendations/refresh/", endpoint(v.Recommendations, "post")),
    path("jobs/<uuid:pk>/match/", endpoint(v.Recommendations, "get")),
    path("jobs/<uuid:pk>/apply/", v.Apply.as_view()),
    path("jobs/<uuid:pk>/report/", v.Report.as_view()),
    path("jobs/<uuid:job_id>/applications/", endpoint(v.Applications, "get")),
    path("applications/me/", endpoint(v.Applications, "get")),
    path("applications/<uuid:pk>/", endpoint(v.Applications, "get")),
    path("applications/<uuid:pk>/status/", endpoint(v.Applications, "patch")),
    path("applications/<uuid:pk>/withdraw/", endpoint(v.Applications, "post")),
    path("recruiters/company/", v.CompanyMe.as_view()),
    path("recruiters/jobs/", v.RecruiterJobs.as_view()),
    path("recruiters/jobs/<uuid:job_id>/candidates/", endpoint(v.Applications, "get")),
    path("recruiters/dashboard/", v.RoleDashboard.as_view(role="recruiter")),
    path("recruiters/analytics/", v.RoleDashboard.as_view(role="recruiter")),
    path("saved-jobs/", endpoint(v.SavedJobs, "get", "post")),
    path("saved-jobs/<uuid:pk>/", endpoint(v.SavedJobs, "delete")),
    path("notifications/", endpoint(v.Notifications, "get")),
    path("notifications/read-all/", endpoint(v.Notifications, "post")),
    path("notifications/<uuid:pk>/read/", endpoint(v.Notifications, "patch")),
    path("account/data/", v.Privacy.as_view()),
    path("admin/analytics/", v.RoleDashboard.as_view(role="admin")),
    path("admin/users/", endpoint(v.Administration, "get", section="users")),
    path("admin/users/<uuid:pk>/status/", endpoint(v.Administration, "patch", section="users")),
    path("admin/recruiters/pending/", endpoint(v.Administration, "get", section="recruiters")),
    path("admin/recruiters/<uuid:pk>/verify/", endpoint(v.Administration, "post", section="recruiters")),
    path("admin/reports/", endpoint(v.Administration, "get", section="reports")),
    path("admin/reports/<uuid:pk>/", endpoint(v.Administration, "patch", section="reports")),
    path("admin/jobs/", endpoint(v.Administration, "get", section="jobs")),
    path("admin/jobs/<uuid:pk>/", endpoint(v.Administration, "patch", section="jobs")),
    *router.urls,
]
urlpatterns = [
    path("api/v1/", include(api)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    path("manage/", site.urls),
    path("health/live/", v.live),
    path("health/ready/", v.ready),
]
