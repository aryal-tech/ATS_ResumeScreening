import uuid

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.utils.text import slugify

from apps.accounts.models import Organization
from engine import JobDoc, analyze_job, parse_skill_list
from engine.experience import EDUCATION_LEVELS

CURRENCIES = [("NPR", "NPR"), ("INR", "INR"), ("BDT", "BDT"), ("PKR", "PKR"), ("LKR", "LKR"), ("USD", "USD")]
COUNTRIES = [("NP", "Nepal"), ("IN", "India"), ("BD", "Bangladesh"), ("PK", "Pakistan"), ("LK", "Sri Lanka"),
             ("BT", "Bhutan"), ("MV", "Maldives"), ("AE", "United Arab Emirates"), ("US", "United States"),
             ("GB", "United Kingdom"), ("AU", "Australia")]


class Job(models.Model):
    DRAFT, OPEN, CLOSED = "draft", "open", "closed"
    STATUSES = [(DRAFT, "Draft"), (OPEN, "Open"), (CLOSED, "Closed")]
    # Values follow schema.org JobPosting employmentType (Google for Jobs).
    EMPLOYMENT_TYPES = [("FULL_TIME", "Full-time"), ("PART_TIME", "Part-time"), ("CONTRACTOR", "Contract"),
                        ("TEMPORARY", "Temporary"), ("INTERN", "Internship"), ("VOLUNTEER", "Volunteer")]
    WORKPLACES = [("onsite", "On-site"), ("hybrid", "Hybrid"), ("remote", "Remote")]
    SALARY_PERIODS = [("MONTH", "per month"), ("YEAR", "per year"), ("HOUR", "per hour")]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="jobs")
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=200, unique=True)
    department = models.CharField(max_length=120, blank=True)
    description = models.TextField(help_text="Paste the full job description. Use headings like "
                                             "'Responsibilities', 'Requirements' and 'Nice to have'.")
    employment_type = models.CharField(max_length=16, choices=EMPLOYMENT_TYPES, default="FULL_TIME")
    workplace = models.CharField(max_length=10, choices=WORKPLACES, default="onsite")
    city = models.CharField(max_length=120, blank=True)
    country = models.CharField(max_length=2, choices=COUNTRIES, default="NP")
    salary_min = models.PositiveIntegerField(null=True, blank=True)
    salary_max = models.PositiveIntegerField(null=True, blank=True)
    salary_currency = models.CharField(max_length=3, choices=CURRENCIES, default="NPR")
    salary_period = models.CharField(max_length=5, choices=SALARY_PERIODS, default="MONTH")
    show_salary = models.BooleanField(default=True)

    must_have = models.TextField(blank=True, help_text="Comma-separated. Leave empty to detect from the description.")
    nice_to_have = models.TextField(blank=True, help_text="Comma-separated. Leave empty to detect from the description.")
    min_years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True,
                                    verbose_name="Minimum years of experience")
    education_level = models.PositiveSmallIntegerField(
        null=True, blank=True, choices=[(k, v) for k, v in EDUCATION_LEVELS.items() if k >= 2],
        verbose_name="Minimum education")
    weights = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=10, choices=STATUSES, default=DRAFT, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)
    valid_through = models.DateField(null=True, blank=True, verbose_name="Apply before")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "-published_at"])]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(f"{self.title} {self.organization.name} {self.city}")[:180] or "job"
            self.slug = f"{base}-{get_random_string(5).lower()}"
        if self.status == self.OPEN and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("web:job_detail", args=[self.slug])

    @property
    def is_public(self):
        if self.status != self.OPEN:
            return False
        return not self.valid_through or self.valid_through >= timezone.localdate()

    @property
    def location_label(self):
        place = ", ".join(p for p in [self.city, self.get_country_display()] if p)
        if self.workplace == "remote":
            return f"Remote ({place})" if place else "Remote"
        if self.workplace == "hybrid":
            return f"Hybrid · {place}"
        return place

    @property
    def salary_label(self):
        if not self.show_salary or not (self.salary_min or self.salary_max):
            return ""
        lo, hi = self.salary_min, self.salary_max
        if lo and hi:
            amount = f"{lo:,} - {hi:,}"
        else:
            amount = f"{(lo or hi):,}" + ("+" if lo else "")
        return f"{self.salary_currency} {amount} {self.get_salary_period_display()}"

    def job_doc(self) -> JobDoc:
        """Engine view of this job: detected requirements, overridden by the recruiter's fields."""
        doc = analyze_job(self.description, self.title)
        must = parse_skill_list(self.must_have)
        nice = parse_skill_list(self.nice_to_have)
        if must:
            doc.must_have = must
        if nice or must:
            doc.nice_to_have = [s for s in (nice or doc.nice_to_have) if s not in doc.must_have]
        if self.min_years is not None:
            doc.min_years = float(self.min_years) or None
        if self.education_level is not None:
            doc.education_level = self.education_level or None
        return doc


def resume_upload_to(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"resumes/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.{ext[:5]}"


class Resume(models.Model):
    """An uploaded resume file. Owned by a candidate, or by the organization that uploaded it."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
                              related_name="resumes")
    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.CASCADE,
                                     related_name="resumes")
    file = models.FileField(upload_to=resume_upload_to)
    original_name = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64, db_index=True)
    size = models.PositiveIntegerField(default=0)
    text = models.TextField(blank=True)
    profile = models.JSONField(default=dict, blank=True)
    parse_error = models.CharField(max_length=255, blank=True)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.original_name


class Application(models.Model):
    NEW, SCREENING, SHORTLISTED, INTERVIEW, OFFER, HIRED, REJECTED = (
        "new", "screening", "shortlisted", "interview", "offer", "hired", "rejected")
    STAGES = [(NEW, "New"), (SCREENING, "Screening"), (SHORTLISTED, "Shortlisted"), (INTERVIEW, "Interview"),
              (OFFER, "Offer"), (HIRED, "Hired"), (REJECTED, "Rejected")]
    PENDING, PROCESSING, DONE, FAILED = "pending", "processing", "done", "failed"
    STATUSES = [(PENDING, "Queued"), (PROCESSING, "Analysing"), (DONE, "Scored"), (FAILED, "Failed")]
    SOURCES = [("applied", "Applied"), ("uploaded", "Uploaded by team")]

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name="applications")
    resume_sha256 = models.CharField(max_length=64)
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="applications")
    name = models.CharField(max_length=150, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    cover_letter = models.TextField(blank=True)
    source = models.CharField(max_length=10, choices=SOURCES, default="applied")
    stage = models.CharField(max_length=12, choices=STAGES, default=NEW, db_index=True)
    status = models.CharField(max_length=12, choices=STATUSES, default=PENDING, db_index=True)
    score = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)
    result = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=255, blank=True)
    consent_at = models.DateTimeField(null=True, blank=True)
    scored_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-score", "created_at"]
        constraints = [models.UniqueConstraint(fields=["job", "resume_sha256"], name="unique_resume_per_job")]

    def __str__(self):
        return f"{self.display_name} → {self.job}"

    @property
    def display_name(self):
        return self.name or self.result.get("profile", {}).get("name") or self.resume.original_name

    @property
    def blind_label(self):
        return f"Candidate {self.pk:05d}"

    @property
    def band(self):
        return self.result.get("band", "")

    @property
    def band_label(self):
        return self.result.get("band_label", "")

    @property
    def must_summary(self):
        items = self.result.get("must_have", [])
        if not items:
            return ""
        met = sum(1 for i in items if i["status"] in ("matched", "listed"))
        return f"{met}/{len(items)}"


class Note(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    body = models.TextField(max_length=4000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class StageEvent(models.Model):
    """Audit trail of every stage change: who moved whom, when."""
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="events")
    from_stage = models.CharField(max_length=12, blank=True)
    to_stage = models.CharField(max_length=12)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class CorpusState(models.Model):
    """Platform-wide document frequencies for BM25 (one row). Keeps keyword scores stable across runs."""
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)
