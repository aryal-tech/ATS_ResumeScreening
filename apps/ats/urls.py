from django.urls import path

from . import views

app_name = "ats"

urlpatterns = [
    # Employer workspace
    path("app/", views.dashboard, name="dashboard"),
    path("app/jobs/new/", views.job_create, name="job_create"),
    path("app/jobs/analyze/", views.analyze_description, name="analyze_description"),
    path("app/jobs/<int:pk>/", views.job_pipeline, name="job_pipeline"),
    path("app/jobs/<int:pk>/edit/", views.job_edit, name="job_edit"),
    path("app/jobs/<int:pk>/upload/", views.job_upload, name="job_upload"),
    path("app/jobs/<int:pk>/status/", views.job_status, name="job_status"),
    path("app/jobs/<int:pk>/weights/", views.job_weights, name="job_weights"),
    path("app/jobs/<int:pk>/export.csv", views.job_export, name="job_export"),
    path("app/candidates/<int:pk>/", views.application_detail, name="application_detail"),
    path("app/candidates/<int:pk>/stage/", views.application_stage, name="application_stage"),
    path("app/candidates/<int:pk>/note/", views.application_note, name="application_note"),
    path("app/candidates/<int:pk>/rescore/", views.application_rescore, name="application_rescore"),
    path("files/resume/<int:pk>/", views.resume_download, name="resume_download"),
    # Job seeker
    path("me/", views.candidate_home, name="candidate_home"),
    path("me/resumes/upload/", views.candidate_resume_upload, name="candidate_resume_upload"),
    path("me/resumes/<int:pk>/delete/", views.candidate_resume_delete, name="candidate_resume_delete"),
    path("jobs/<slug:slug>/match/", views.candidate_match, name="candidate_match"),
]
