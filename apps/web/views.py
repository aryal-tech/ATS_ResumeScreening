from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from apps.accounts.models import Organization
from apps.ats.forms import ApplyForm
from apps.ats.models import Application, Job
from apps.ats.services import store_resume, validate_upload
from apps.ats.tasks import enqueue
from engine import ExtractionError, analyze_job, extract_text, parse_resume, resume_checks, score_resume

from . import seo
from .ratelimit import client_ip, hit_limit

CHECKER_FAQ = [
    ("What is an ATS resume checker?",
     "Applicant tracking systems (ATS) read your resume before a person does. This free checker reads your "
     "resume the same way, scores how readable it is, and, if you paste a job description, shows how well "
     "you match it and what is missing."),
    ("Is my resume stored?",
     "No. Files checked with the free tool are analysed in memory and are not saved."),
    ("How is the match score calculated?",
     "The score combines must-have skills, how well your experience covers each job requirement (using a "
     "language model that runs on our own servers), years of relevant experience, education and keyword "
     "relevance. Every part of the score is shown with the evidence from your resume."),
    ("Which file types are supported?",
     "Text-based PDF, DOCX and TXT, up to 5 MB. Scanned images cannot be read by most ATS software."),
    ("Is it free?",
     "Yes. The resume checker is free for job seekers, with no sign-up required."),
]


def open_jobs():
    today = timezone.localdate()
    return (Job.objects.filter(status=Job.OPEN).filter(Q(valid_through__isnull=True) | Q(valid_through__gte=today))
            .select_related("organization"))


def home(request):
    return render(request, "web/home.html", {
        "latest_jobs": open_jobs().order_by("-published_at")[:6],
        "ld": [seo.organization_ld(), seo.website_ld(), seo.software_ld()],
    })


def page(template, **extra):
    def view(request):
        return render(request, f"web/{template}.html", extra)
    view.__name__ = f"page_{template}"
    return view


def how_scoring_works(request):
    from engine import DEFAULT_WEIGHTS, LABELS

    weights = [(LABELS[k], v) for k, v in DEFAULT_WEIGHTS.items()]
    return render(request, "web/how_scoring_works.html", {"weights": weights})


# ---------------------------------------------------------------------------
# Job board and careers pages
# ---------------------------------------------------------------------------

def job_list(request, city_slug=None):
    jobs = open_jobs()
    q = (request.GET.get("q") or "").strip()[:100]
    city = None
    if city_slug:
        cities = {slugify(c): c for c in open_jobs().exclude(city="").values_list("city", flat=True).distinct()}
        city = cities.get(city_slug)
        if not city:
            raise Http404
        jobs = jobs.filter(city__iexact=city)
    if q:
        jobs = jobs.filter(Q(title__icontains=q) | Q(organization__name__icontains=q) | Q(description__icontains=q))
    etype = request.GET.get("type", "")
    if etype in dict(Job.EMPLOYMENT_TYPES):
        jobs = jobs.filter(employment_type=etype)
    workplace = request.GET.get("workplace", "")
    if workplace in dict(Job.WORKPLACES):
        jobs = jobs.filter(workplace=workplace)
    page_obj = Paginator(jobs.order_by("-published_at"), 20).get_page(request.GET.get("page"))
    top_cities = (open_jobs().exclude(city="").values_list("city", flat=True).distinct()[:12])
    filtered = bool(q or etype or workplace or request.GET.get("page"))
    return render(request, "web/job_list.html", {
        "page_obj": page_obj, "q": q, "city": city, "etype": etype, "workplace": workplace,
        "types": Job.EMPLOYMENT_TYPES, "workplaces": Job.WORKPLACES,
        "cities": [(c, slugify(c)) for c in top_cities],
        "noindex": filtered or not page_obj.object_list,
    })


def job_detail(request, slug):
    job = get_object_or_404(Job.objects.select_related("organization"), slug=slug)
    if job.status == Job.DRAFT:
        if not (request.user.is_authenticated and request.user.organization_id == job.organization_id):
            raise Http404
    ld = [seo.breadcrumbs_ld([("Jobs", "/jobs/"), (job.title, job.get_absolute_url())])]
    if job.is_public:
        ld.append(seo.job_posting_ld(job))
    return render(request, "web/job_detail.html", {
        "job": job, "org": job.organization, "ld": ld, "skills": job.job_doc().must_have[:12],
        "noindex": not job.is_public,
        "similar": open_jobs().filter(organization=job.organization).exclude(pk=job.pk)[:4],
    })


def job_apply(request, slug):
    job = get_object_or_404(Job.objects.select_related("organization"), slug=slug)
    if not job.is_public:
        messages.info(request, "This job is no longer accepting applications.")
        return redirect(job.get_absolute_url())
    user = request.user if request.user.is_authenticated else None
    if user and user.is_recruiter:
        messages.info(request, "You are signed in as an employer. Sign in as a job seeker to apply.")
        return redirect(job.get_absolute_url())
    saved = list(user.resumes.all()) if user else []
    initial = {"full_name": user.full_name, "email": user.email, "phone": user.phone} if user else {}
    form = ApplyForm(request.POST or None, request.FILES or None, saved_resumes=saved, initial=initial)
    if request.method == "POST":
        if hit_limit(f"apply:{client_ip(request)}", limit=20, window=3600):
            messages.error(request, "Too many applications from this network. Try again later.")
        elif form.is_valid():
            d = form.cleaned_data
            try:
                if d.get("saved_resume"):
                    resume = next(r for r in saved if str(r.pk) == d["saved_resume"])
                else:
                    resume = store_resume(d["resume_file"], owner=user)
            except ValidationError as exc:
                form.add_error("resume_file", " ".join(exc.messages))
            else:
                try:
                    with transaction.atomic():
                        app = Application.objects.create(
                            job=job, resume=resume, resume_sha256=resume.sha256, candidate=user,
                            name=d["full_name"], email=d["email"].lower(), phone=d.get("phone", ""),
                            cover_letter=d.get("cover_letter", ""), source="applied", consent_at=timezone.now())
                except IntegrityError:
                    messages.info(request, "You have already applied to this job with this resume.")
                    return redirect(job.get_absolute_url())
                transaction.on_commit(lambda: enqueue([app.pk]))
                return render(request, "web/apply_done.html", {"job": job, "user_has_account": bool(user)})
    return render(request, "web/job_apply.html", {"job": job, "form": form, "noindex": True})


def company(request, slug):
    org = get_object_or_404(Organization, slug=slug)
    jobs = open_jobs().filter(organization=org).order_by("-published_at")
    ld = seo.breadcrumbs_ld([("Companies", "/jobs/"), (org.name, org.get_absolute_url())])
    return render(request, "web/company.html", {"org": org, "jobs": jobs, "ld": [ld],
                                                "noindex": not jobs and not org.about})


# ---------------------------------------------------------------------------
# Free ATS resume checker (job seekers, no sign-up; nothing is stored)
# ---------------------------------------------------------------------------

def resume_checker(request):
    context = {"faq": CHECKER_FAQ, "ld": [seo.faq_ld(CHECKER_FAQ), seo.software_ld()]}
    if request.method == "POST":
        f = request.FILES.get("resume")
        jd = (request.POST.get("job_description") or "").strip()[:30000]
        context["jd"] = jd
        if hit_limit(f"checker:{client_ip(request)}", limit=20, window=3600):
            messages.error(request, "You have reached the hourly limit. Try again in a while.")
        elif not f:
            messages.error(request, "Choose your resume file.")
        else:
            try:
                data = validate_upload(f)
                text = extract_text(data, f.name)
            except (ValidationError, ExtractionError) as exc:
                messages.error(request, " ".join(getattr(exc, "messages", [str(exc)])))
            else:
                doc = parse_resume(text)
                context["quality"] = resume_checks(doc)
                context["profile"] = doc.profile_dict()
                if len(jd.split()) >= 15:
                    context["r"] = score_resume(analyze_job(jd), doc)
                elif jd:
                    messages.info(request, "The job description was too short to compare. Paste the full text.")
                context["filename"] = f.name
    return render(request, "web/resume_checker.html", context)


# ---------------------------------------------------------------------------
# SEO plumbing
# ---------------------------------------------------------------------------

@require_GET
@cache_control(max_age=86400, public=True)
def robots_txt(request):
    lines = [
        "User-agent: *",
        "Disallow: /app/",
        "Disallow: /me/",
        "Disallow: /accounts/",
        "Disallow: /files/",
        "Disallow: /admin/",
        "Disallow: /jobs/*/apply/",
        "Allow: /",
        "",
        f"Sitemap: {settings.SITE_URL}/sitemap.xml",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain")


@require_GET
def healthz(request):
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
    except Exception:
        return JsonResponse({"ok": False}, status=503)
    return JsonResponse({"ok": True})
