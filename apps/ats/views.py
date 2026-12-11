import csv
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from engine import DEFAULT_WEIGHTS, job_suggestions, redact

from .forms import BulkUploadForm, JobForm, NoteForm, ResumeUploadForm, WeightsForm
from .models import Application, Job, Resume, StageEvent
from .services import preview_match, store_resume
from .tasks import enqueue, rescore_job


def recruiter_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_recruiter:
            raise PermissionDenied("Employer account required.")
        return view(request, *args, **kwargs)
    return wrapper


def candidate_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_candidate:
            return redirect("ats:dashboard")
        return view(request, *args, **kwargs)
    return wrapper


def _org_job(request, pk) -> Job:
    return get_object_or_404(Job, pk=pk, organization=request.user.organization)


def _org_application(request, pk) -> Application:
    return get_object_or_404(Application.objects.select_related("job", "resume"), pk=pk,
                             job__organization=request.user.organization)


# ---------------------------------------------------------------------------
# Recruiter
# ---------------------------------------------------------------------------

@recruiter_required
def dashboard(request):
    org = request.user.organization
    jobs = (Job.objects.filter(organization=org)
            .annotate(n_apps=Count("applications"),
                      n_new=Count("applications", filter=Q(applications__stage=Application.NEW)),
                      n_short=Count("applications", filter=Q(applications__stage=Application.SHORTLISTED)))
            .order_by("status", "-created_at"))
    recent = (Application.objects.filter(job__organization=org).select_related("job", "resume")
              .order_by("-created_at")[:8])
    return render(request, "ats/dashboard.html", {"jobs": jobs, "recent": recent, "org": org})


@recruiter_required
def job_create(request):
    form = JobForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        job = form.save(commit=False)
        job.organization = request.user.organization
        job.created_by = request.user
        job.save()
        messages.success(request, "Job created." + (" It is live on your careers page." if job.is_public else ""))
        return redirect("ats:job_pipeline", pk=job.pk)
    return render(request, "ats/job_form.html", {"form": form, "job": None})


@recruiter_required
def job_edit(request, pk):
    job = _org_job(request, pk)
    before = (job.description, job.title, job.must_have, job.nice_to_have, job.min_years, job.education_level)
    form = JobForm(request.POST or None, instance=job)
    if request.method == "POST" and form.is_valid():
        job = form.save()
        after = (job.description, job.title, job.must_have, job.nice_to_have, job.min_years, job.education_level)
        if before != after and job.applications.exists():
            transaction.on_commit(lambda: rescore_job.delay(job.pk))
            messages.info(request, "Requirements changed: all candidates are being re-scored.")
        messages.success(request, "Job saved.")
        return redirect("ats:job_pipeline", pk=job.pk)
    return render(request, "ats/job_form.html", {"form": form, "job": job})


@recruiter_required
@require_POST
def analyze_description(request):
    """Auto-fill must-have/nice-to-have/years/education from a pasted description."""
    text = request.POST.get("description", "")[:30000]
    title = request.POST.get("title", "")[:160]
    if len(text.split()) < 15:
        return JsonResponse({"ok": False, "error": "Paste a longer job description first."}, status=400)
    return JsonResponse({"ok": True, **job_suggestions(text, title)})


@recruiter_required
def job_pipeline(request, pk):
    job = _org_job(request, pk)
    apps = job.applications.select_related("resume")
    stage = request.GET.get("stage", "")
    if stage in dict(Application.STAGES):
        apps = apps.filter(stage=stage)
    min_score = request.GET.get("min", "")
    if min_score.isdigit():
        apps = apps.filter(score__gte=int(min_score))
    if request.GET.get("must") == "1":
        apps = [a for a in apps if a.result.get("meets_all_must_haves")]
    else:
        apps = list(apps)
    apps.sort(key=lambda a: (a.status != Application.DONE, -(a.score or 0), a.created_at))
    counts = dict(job.applications.values_list("stage").annotate(n=Count("id")))
    pending = job.applications.filter(status__in=[Application.PENDING, Application.PROCESSING]).count()
    job_doc = job.job_doc()
    return render(request, "ats/job_pipeline.html", {
        "job": job, "applications": apps, "stages": Application.STAGES, "stage": stage,
        "counts": counts, "total": sum(counts.values()), "pending": pending, "min_score": min_score,
        "must_only": request.GET.get("must") == "1", "upload_form": BulkUploadForm(),
        "blind": request.user.organization.blind_screening, "job_doc": job_doc,
    })


@recruiter_required
@require_POST
def job_upload(request, pk):
    job = _org_job(request, pk)
    form = BulkUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Choose at least one resume file.")
        return redirect("ats:job_pipeline", pk=job.pk)
    created, skipped, errors = [], 0, []
    for f in form.cleaned_data["files"]:
        try:
            resume = store_resume(f, organization=job.organization, extract=False)
        except ValidationError as exc:
            errors.append(" ".join(exc.messages))
            continue
        try:
            with transaction.atomic():
                app = Application.objects.create(job=job, resume=resume, resume_sha256=resume.sha256,
                                                 source="uploaded")
            created.append(app.pk)
        except IntegrityError:
            resume.file.delete(save=False)
            resume.delete()
            skipped += 1
    transaction.on_commit(lambda: enqueue(created))
    if created:
        messages.success(request, f"{len(created)} resume(s) added. Scores appear as each one is analysed.")
    if skipped:
        messages.info(request, f"{skipped} duplicate resume(s) skipped: already in this job.")
    for e in errors[:5]:
        messages.error(request, e)
    return redirect("ats:job_pipeline", pk=job.pk)


@recruiter_required
def job_status(request, pk):
    """Polled by the pipeline page while resumes are being analysed."""
    job = _org_job(request, pk)
    pending = job.applications.filter(status__in=[Application.PENDING, Application.PROCESSING]).count()
    return JsonResponse({"pending": pending, "total": job.applications.count()})


@recruiter_required
def job_weights(request, pk):
    job = _org_job(request, pk)
    form = WeightsForm(request.POST or None, initial={**DEFAULT_WEIGHTS, **(job.weights or {})})
    if request.method == "POST" and form.is_valid():
        job.weights = form.cleaned_data
        job.save(update_fields=["weights", "updated_at"])
        transaction.on_commit(lambda: rescore_job.delay(job.pk))
        messages.success(request, "Scoring weights saved. Candidates are being re-scored.")
        return redirect("ats:job_pipeline", pk=job.pk)
    return render(request, "ats/job_weights.html", {"job": job, "form": form})


@recruiter_required
def job_export(request, pk):
    job = _org_job(request, pk)
    blind = request.user.organization.blind_screening
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{job.slug}-candidates.csv"'
    writer = csv.writer(response)
    writer.writerow(["Rank", "Candidate", "Email", "Phone", "Score", "Match", "Must-haves", "Experience (yrs)",
                     "Stage", "Source", "Applied"])
    apps = sorted(job.applications.select_related("resume"), key=lambda a: -(a.score or -1))
    for i, a in enumerate(apps, 1):
        exp = a.result.get("experience", {}).get("years")
        writer.writerow([i, a.blind_label if blind else a.display_name, "" if blind else a.email,
                         "" if blind else a.phone, a.score if a.score is not None else "", a.band_label,
                         a.must_summary, exp if exp is not None else "", a.get_stage_display(),
                         a.get_source_display(), a.created_at.date().isoformat()])
    return response


@recruiter_required
def application_detail(request, pk):
    app = _org_application(request, pk)
    blind = request.user.organization.blind_screening and request.GET.get("reveal") != "1"
    text = app.resume.text
    if blind:
        text = redact(text, app.result.get("profile", {}).get("name", "") or app.name)
    siblings = list(app.job.applications.filter(status=Application.DONE).order_by("-score", "created_at")
                    .values_list("pk", flat=True))
    idx = siblings.index(app.pk) if app.pk in siblings else -1
    return render(request, "ats/application_detail.html", {
        "app": app, "r": app.result, "blind": blind, "resume_text": text, "stages": Application.STAGES,
        "note_form": NoteForm(), "notes": app.notes.select_related("author"),
        "events": app.events.select_related("actor")[:20],
        "rank": idx + 1 if idx >= 0 else None, "ranked_total": len(siblings),
        "prev_id": siblings[idx - 1] if idx > 0 else None,
        "next_id": siblings[idx + 1] if 0 <= idx < len(siblings) - 1 else None,
    })


@recruiter_required
@require_POST
def application_stage(request, pk):
    app = _org_application(request, pk)
    to = request.POST.get("stage")
    if to not in dict(Application.STAGES):
        return JsonResponse({"ok": False, "error": "Unknown stage"}, status=400)
    if to != app.stage:
        StageEvent.objects.create(application=app, from_stage=app.stage, to_stage=to, actor=request.user)
        app.stage = to
        app.save(update_fields=["stage", "updated_at"])
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"ok": True, "stage": app.get_stage_display()})
    messages.success(request, f"Moved to {app.get_stage_display()}.")
    back = request.POST.get("back")
    if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}):
        return redirect(back)
    return redirect("ats:application_detail", pk=app.pk)


@recruiter_required
@require_POST
def application_note(request, pk):
    app = _org_application(request, pk)
    form = NoteForm(request.POST)
    if form.is_valid():
        note = form.save(commit=False)
        note.application = app
        note.author = request.user
        note.save()
    return redirect("ats:application_detail", pk=app.pk)


@recruiter_required
@require_POST
def application_rescore(request, pk):
    app = _org_application(request, pk)
    app.status = Application.PENDING
    app.save(update_fields=["status", "updated_at"])
    transaction.on_commit(lambda: enqueue([app.pk]))
    return redirect("ats:application_detail", pk=app.pk)


@login_required
def resume_download(request, pk):
    resume = get_object_or_404(Resume, pk=pk)
    user = request.user
    allowed = (resume.owner_id == user.pk
               or (user.is_recruiter and (resume.organization_id == user.organization_id
                                          or resume.applications.filter(job__organization=user.organization)
                                          .exists())))
    if not allowed:
        raise Http404
    if user.is_recruiter and user.organization.blind_screening and request.GET.get("reveal") != "1":
        raise PermissionDenied("Blind screening is on. Reveal the candidate first.")
    return FileResponse(resume.file.open("rb"), as_attachment=True, filename=resume.original_name)


# ---------------------------------------------------------------------------
# Candidate (job seeker)
# ---------------------------------------------------------------------------

@candidate_required
def candidate_home(request):
    applications = (request.user.applications.select_related("job", "job__organization")
                    .order_by("-created_at"))
    resumes = request.user.resumes.all()
    return render(request, "candidate/home.html", {
        "applications": applications, "resumes": resumes, "upload_form": ResumeUploadForm(),
    })


@candidate_required
@require_POST
def candidate_resume_upload(request):
    form = ResumeUploadForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            resume = store_resume(form.cleaned_data["file"], owner=request.user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            if not request.user.resumes.filter(is_default=True).exists():
                resume.is_default = True
                resume.save(update_fields=["is_default"])
            if resume.parse_error:
                messages.warning(request, f"Saved, but we could not read the text: {resume.parse_error}")
            else:
                messages.success(request, "Resume saved.")
    else:
        messages.error(request, "Choose a file to upload.")
    return redirect(request.POST.get("next") or "ats:candidate_home")


@candidate_required
@require_POST
def candidate_resume_delete(request, pk):
    resume = get_object_or_404(Resume, pk=pk, owner=request.user)
    if resume.applications.exists():
        messages.error(request, "This resume is attached to an application and cannot be deleted.")
    else:
        resume.file.delete(save=False)
        resume.delete()
        messages.success(request, "Resume deleted.")
    return redirect("ats:candidate_home")


@candidate_required
@require_POST
def candidate_match(request, slug):
    """'Check my match': score the candidate's resume against a public job. Nothing is stored."""
    job = get_object_or_404(Job, slug=slug, status=Job.OPEN)
    resume_id = request.POST.get("resume")
    resumes = request.user.resumes.exclude(text="")
    resume = resumes.filter(pk=resume_id).first() if resume_id else resumes.order_by("-is_default").first()
    if not resume:
        messages.info(request, "Upload a resume first, then check your match.")
        return redirect("ats:candidate_home")
    result = preview_match(job, resume.text)
    return render(request, "candidate/match.html", {"job": job, "r": result, "resume": resume,
                                                    "checked_at": timezone.now()})
