# UnrealIQ Hire

**Explainable AI applicant tracking system for South Asia, developed by UnrealIQ Solutions.**

Two-sided hiring platform:

- **Employers / recruiters**: post jobs, bulk-upload resumes, get a ranked shortlist with the evidence behind every score, run a hiring pipeline with notes and an audit trail, use blind screening, and export to CSV. Each job gets a careers page indexed by Google for Jobs.
- **Job seekers**: free ATS resume checker (no sign-up, nothing stored), match score before applying, one-click apply and application tracking.

## Matching engine (`engine/`)

Hybrid, explainable, CPU-only. **No paid AI API.**

| Signal | How |
|---|---|
| Must-have / nice-to-have skills | ~300-skill taxonomy with aliases (k8s → Kubernetes) and implication links (PostgreSQL → SQL, partial credit). Evidence strength depends on section: used in experience > only listed. |
| Job requirements | Each JD requirement line is matched to the closest resume chunk with local embeddings (`BAAI/bge-small-en-v1.5` via fastembed/ONNX). Falls back to token overlap if the model is unavailable. |
| Experience | Date-range timeline with overlap merging; Bikram Sambat years converted; **relevant** years (roles using the job's skills) count fully, other years count at 25%. |
| Keywords | BM25 with platform-wide document frequencies, so scores are stable across batches. |
| Education | Level detection incl. South Asian degrees (BBS, BIM, CSIT, +2/NEB, SEE/SLC…). |

Each part's weight is adjustable per job. Name, gender, age, religion, caste, marital status, photo and institution are never scored. The engine has no Django imports and can be tested on its own.

## Stack

Django 6 · PostgreSQL 16 · Redis · Celery · Caddy (automatic HTTPS) · WhiteNoise · Docker Compose.

## Run locally (Docker)

```bash
cp .env.example .env          # set DJANGO_SECRET_KEY and POSTGRES_PASSWORD
docker compose up -d --build
docker compose run --rm web manage createsuperuser
# open http://localhost  (admin at /admin/)
```

## Deploy to a VPS (Ubuntu, 4 GB RAM recommended)

1. Point your domain's DNS A record to the server.
2. Install Docker and clone the repo.
3. `cp .env.example .env` and set:
   - `DOMAIN=hire.yourdomain.com`, `SITE_URL=https://hire.yourdomain.com`
   - `DJANGO_ALLOWED_HOSTS=hire.yourdomain.com`, `DJANGO_CSRF_TRUSTED_ORIGINS=https://hire.yourdomain.com`
   - `DJANGO_SECURE=1`, strong `DJANGO_SECRET_KEY` and `POSTGRES_PASSWORD`
   - SMTP settings (any transactional email provider) so password reset works
4. `docker compose up -d --build`, then `docker compose run --rm web manage createsuperuser`.
5. Submit `https://hire.yourdomain.com/sitemap.xml` in Google Search Console.

Caddy gets and renews the TLS certificate automatically.

### Backups

```bash
docker compose exec db pg_dump -U unrealiq unrealiq | gzip > backup-$(date +%F).sql.gz
docker run --rm -v resumescreening_media:/m -v "$PWD":/b alpine tar czf /b/media-$(date +%F).tgz -C /m .
```

Schedule both daily (cron) and copy them off the server.

## Development without Docker

```bash
python -m venv .venv && .venv/Scripts/activate      # Windows; use bin/activate elsewhere
pip install -r requirements.txt
set DJANGO_DEBUG=1                                   # export on Linux/macOS
python manage.py migrate && python manage.py runserver
```

Without `POSTGRES_HOST` it uses SQLite; without `REDIS_URL` background tasks run inline.

## Tests

```bash
DJANGO_TESTING=1 ENABLE_SEMANTIC=0 python manage.py test tests
TEST_SEMANTIC=1 python -m unittest tests.test_engine.SemanticTests   # embedding model test
```

## SEO built in

Server-rendered pages, canonical URLs, Open Graph/Twitter cards, `robots.txt`, sitemap index (static pages, jobs, companies, city pages), JSON-LD for `JobPosting` (Google for Jobs), `Organization`, `WebSite` search box, `SoftwareApplication`, `FAQPage` and `BreadcrumbList`. No render-blocking web fonts. Private areas are disallowed in robots, and filtered/empty listings are `noindex`.

## Before launch: checklist

- [ ] Legal review of `templates/web/privacy.html` and `terms.html` (drafts)
- [ ] Real `SUPPORT_EMAIL` and SMTP credentials
- [ ] Google Search Console + sitemap submission
- [ ] Daily backups scheduled
