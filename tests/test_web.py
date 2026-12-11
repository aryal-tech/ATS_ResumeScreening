"""End-to-end tests of the web app (Django test client, SQLite, Celery eager)."""
import json
import os
import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import Organization, User
from apps.ats.models import Application, Job, StageEvent

FIX = Path(__file__).parent / "fixtures"
os.environ.setdefault("ENABLE_SEMANTIC", "0")
MEDIA = tempfile.mkdtemp(prefix="uiq-test-media-")


def upload(name):
    return SimpleUploadedFile(name.replace("resume_", ""), (FIX / name).read_bytes(), content_type="text/plain")


@override_settings(MEDIA_ROOT=MEDIA)
class FlowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def post(self, *args, **kwargs):
        """POST and run on_commit callbacks (background scoring) like a real request would."""
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(*args, **kwargs)

    def setUp(self):
        self.org = Organization.objects.create(name="PayNepal", city="Kathmandu")
        self.recruiter = User.objects.create_user("hr@paynepal.test", "S3cure-pass!", full_name="HR Lead",
                                                  account_type=User.RECRUITER, organization=self.org,
                                                  org_role=User.OWNER)
        self.job = Job.objects.create(organization=self.org, title="Senior Backend Developer",
                                      description=(FIX / "jd_backend.txt").read_text(), city="Kathmandu",
                                      status=Job.OPEN, salary_min=150000, salary_max=250000)

    # --- public / SEO -----------------------------------------------------
    def test_public_pages_render(self):
        for name in ["web:home", "web:resume_checker", "web:job_list", "web:for_employers", "web:pricing",
                     "web:how_scoring_works", "web:about", "web:privacy", "web:terms", "web:for_job_seekers"]:
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 200, name)
            self.assertContains(r, "UnrealIQ Solutions")

    def test_job_page_has_google_jobs_markup(self):
        r = self.client.get(self.job.get_absolute_url())
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        start = html.index('application/ld+json', html.index("JobPosting") - 400)
        blocks = [b.split("</script>")[0].split(">", 1)[1] for b in html.split('type="application/ld+json"')[1:]]
        posting = next(json.loads(b) for b in blocks if '"JobPosting"' in b)
        self.assertTrue(start)
        self.assertEqual(posting["title"], "Senior Backend Developer")
        self.assertEqual(posting["hiringOrganization"]["name"], "PayNepal")
        self.assertEqual(posting["baseSalary"]["currency"], "NPR")
        self.assertIn('rel="canonical"', html)

    def test_draft_job_hidden(self):
        self.job.status = Job.DRAFT
        self.job.save()
        self.assertEqual(self.client.get(self.job.get_absolute_url()).status_code, 404)

    def test_sitemap_and_robots(self):
        r = self.client.get("/sitemap-jobs.xml")
        self.assertContains(r, self.job.slug)
        r = self.client.get("/robots.txt")
        self.assertContains(r, "Disallow: /app/")
        self.assertContains(r, "Sitemap:")
        self.assertEqual(self.client.get("/sitemap.xml").status_code, 200)
        self.assertContains(self.client.get("/jobs/in/kathmandu/"), "Jobs in Kathmandu")

    def test_resume_checker_with_job_description(self):
        r = self.client.post(reverse("web:resume_checker"), {
            "resume": upload("resume_strong.txt"),
            "job_description": (FIX / "jd_backend.txt").read_text()})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ATS readability")
        self.assertContains(r, "Strong match")

    def test_checker_rejects_bad_file(self):
        bad = SimpleUploadedFile("cv.exe", b"MZ\x90\x00", content_type="application/octet-stream")
        r = self.client.post(reverse("web:resume_checker"), {"resume": bad})
        self.assertContains(r, "only PDF, DOCX or TXT")

    # --- accounts --------------------------------------------------------
    def test_signup_recruiter_creates_org(self):
        r = self.client.post(reverse("accounts:signup"), {
            "account_type": "recruiter", "full_name": "Asha Rai", "email": "asha@acme.test",
            "company_name": "Acme Nepal", "password": "Very-secure-42", "accept_terms": "on"})
        self.assertRedirects(r, reverse("accounts:after_login"), fetch_redirect_response=False)
        user = User.objects.get(email="asha@acme.test")
        self.assertTrue(user.is_recruiter)
        self.assertEqual(user.organization.name, "Acme Nepal")

    def test_signup_candidate_and_duplicate_email(self):
        data = {"account_type": "candidate", "full_name": "Sita Sharma", "email": "sita@mail.test",
                "password": "Very-secure-42", "accept_terms": "on"}
        self.client.post(reverse("accounts:signup"), data)
        self.client.logout()
        r = self.client.post(reverse("accounts:signup"), data)
        self.assertContains(r, "already exists")

    def test_login_rate_limited(self):
        for _ in range(9):
            r = self.client.post(reverse("accounts:login"), {"email": "hr@paynepal.test", "password": "wrong"})
        self.assertContains(r, "Too many login attempts")

    # --- recruiter workflow ------------------------------------------------
    def test_bulk_upload_scores_and_ranks(self):
        self.client.force_login(self.recruiter)
        r = self.post(reverse("ats:job_upload", args=[self.job.pk]), {
            "files": [upload("resume_strong.txt"), upload("resume_medium.txt"), upload("resume_weak.txt"),
                      upload("resume_strong.txt")]})
        self.assertEqual(r.status_code, 302)
        apps = list(self.job.applications.order_by("-score"))
        self.assertEqual(len(apps), 3, "duplicate should be skipped")
        self.assertTrue(all(a.status == Application.DONE for a in apps))
        self.assertEqual(apps[0].name, "Sita Sharma")
        self.assertGreater(apps[0].score, apps[1].score)
        page = self.client.get(reverse("ats:job_pipeline", args=[self.job.pk]))
        self.assertContains(page, "Sita Sharma")
        detail = self.client.get(reverse("ats:application_detail", args=[apps[0].pk]))
        self.assertContains(detail, "Must-have skills")
        self.assertContains(detail, "Reduced PostgreSQL query latency")

    def test_stage_change_logged(self):
        self.client.force_login(self.recruiter)
        self.post(reverse("ats:job_upload", args=[self.job.pk]), {"files": [upload("resume_strong.txt")]})
        app = self.job.applications.get()
        r = self.client.post(reverse("ats:application_stage", args=[app.pk]), {"stage": "shortlisted"},
                             HTTP_X_REQUESTED_WITH="fetch")
        self.assertEqual(r.json()["ok"], True)
        self.assertEqual(StageEvent.objects.get().to_stage, "shortlisted")

    def test_blind_screening_hides_identity(self):
        self.org.blind_screening = True
        self.org.save()
        self.client.force_login(self.recruiter)
        self.post(reverse("ats:job_upload", args=[self.job.pk]), {"files": [upload("resume_medium.txt")]})
        app = self.job.applications.get()
        page = self.client.get(reverse("ats:job_pipeline", args=[self.job.pk]))
        self.assertNotContains(page, "Ram Bahadur")
        detail = self.client.get(reverse("ats:application_detail", args=[app.pk]))
        self.assertNotContains(detail, "ram.thapa@example.com")
        self.assertNotContains(detail, "Hindu")
        self.assertEqual(self.client.get(reverse("ats:resume_download", args=[app.resume.pk])).status_code, 403)

    def test_other_tenant_cannot_see_candidates(self):
        self.client.force_login(self.recruiter)
        self.post(reverse("ats:job_upload", args=[self.job.pk]), {"files": [upload("resume_strong.txt")]})
        app = self.job.applications.get()
        other_org = Organization.objects.create(name="Other Co")
        intruder = User.objects.create_user("x@other.test", "S3cure-pass!", full_name="X",
                                            account_type=User.RECRUITER, organization=other_org)
        self.client.force_login(intruder)
        self.assertEqual(self.client.get(reverse("ats:application_detail", args=[app.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("ats:job_pipeline", args=[self.job.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("ats:resume_download", args=[app.resume.pk])).status_code, 404)

    def test_candidate_cannot_open_recruiter_pages(self):
        cand = User.objects.create_user("c@mail.test", "S3cure-pass!", full_name="C")
        self.client.force_login(cand)
        self.assertEqual(self.client.get(reverse("ats:dashboard")).status_code, 403)

    def test_analyze_endpoint(self):
        self.client.force_login(self.recruiter)
        r = self.client.post(reverse("ats:analyze_description"),
                             {"description": (FIX / "jd_backend.txt").read_text(), "title": "Backend Developer"})
        data = r.json()
        self.assertIn("Django", data["must_have"])
        self.assertEqual(data["min_years"], 3)

    def test_editing_requirements_rescores(self):
        self.client.force_login(self.recruiter)
        self.post(reverse("ats:job_upload", args=[self.job.pk]), {"files": [upload("resume_weak.txt")]})
        before = self.job.applications.get().score
        form = {"title": "Accountant", "employment_type": "FULL_TIME", "workplace": "onsite", "city": "Kathmandu",
                "country": "NP", "description": "We need an accountant.\nRequirements\n- Tally and VAT filing\n"
                "- Knowledge of NFRS and financial statements", "must_have": "Tally, Taxation, NFRS",
                "salary_currency": "NPR", "salary_period": "MONTH", "status": "open"}
        self.post(reverse("ats:job_edit", args=[self.job.pk]), form)
        after = self.job.applications.get().score
        self.assertGreater(after, before)

    # --- candidate workflow ------------------------------------------------
    def test_guest_apply_then_recruiter_sees_it(self):
        r = self.post(reverse("web:job_apply", args=[self.job.slug]), {
            "full_name": "Sita Sharma", "email": "sita@mail.test", "resume_file": upload("resume_strong.txt"),
            "consent": "on"})
        self.assertContains(r, "Application sent")
        app = self.job.applications.get()
        self.assertEqual(app.status, Application.DONE)
        self.assertIsNotNone(app.consent_at)
        r = self.post(reverse("web:job_apply", args=[self.job.slug]), {
            "full_name": "Sita Sharma", "email": "sita@mail.test", "resume_file": upload("resume_strong.txt"),
            "consent": "on"})
        self.assertEqual(self.job.applications.count(), 1)

    def test_candidate_match_preview_and_apply_with_saved_resume(self):
        cand = User.objects.create_user("sita@mail.test", "S3cure-pass!", full_name="Sita Sharma")
        self.client.force_login(cand)
        self.client.post(reverse("ats:candidate_resume_upload"), {"file": upload("resume_strong.txt")})
        resume = cand.resumes.get()
        self.assertTrue(resume.is_default)
        r = self.client.post(reverse("ats:candidate_match", args=[self.job.slug]))
        self.assertContains(r, "Your match for")
        self.assertEqual(self.job.applications.count(), 0, "preview must not create an application")
        self.post(reverse("web:job_apply", args=[self.job.slug]), {
            "full_name": "Sita Sharma", "email": "sita@mail.test", "saved_resume": str(resume.pk), "consent": "on"})
        self.assertEqual(self.job.applications.get().candidate, cand)
        home = self.client.get(reverse("ats:candidate_home"))
        self.assertContains(home, "Senior Backend Developer")

    def test_healthz(self):
        self.assertEqual(self.client.get("/healthz").json(), {"ok": True})
