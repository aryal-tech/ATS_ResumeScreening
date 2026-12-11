from django.urls import path

from . import views

app_name = "web"

urlpatterns = [
    path("", views.home, name="home"),
    path("ats-resume-checker/", views.resume_checker, name="resume_checker"),
    path("for-employers/", views.page("for_employers"), name="for_employers"),
    path("for-job-seekers/", views.page("for_job_seekers"), name="for_job_seekers"),
    path("how-scoring-works/", views.how_scoring_works, name="how_scoring_works"),
    path("pricing/", views.page("pricing"), name="pricing"),
    path("about/", views.page("about"), name="about"),
    path("privacy/", views.page("privacy"), name="privacy"),
    path("terms/", views.page("terms"), name="terms"),
    path("jobs/", views.job_list, name="job_list"),
    path("jobs/in/<slug:city_slug>/", views.job_list, name="jobs_in_city"),
    path("jobs/<slug:slug>/", views.job_detail, name="job_detail"),
    path("jobs/<slug:slug>/apply/", views.job_apply, name="job_apply"),
    path("companies/<slug:slug>/", views.company, name="company"),
    path("robots.txt", views.robots_txt, name="robots"),
    path("healthz", views.healthz, name="healthz"),
]
