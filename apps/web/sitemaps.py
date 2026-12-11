from django.contrib.sitemaps import Sitemap
from django.urls import reverse
from django.utils.text import slugify

from apps.accounts.models import Organization


class SiteSitemap(Sitemap):
    """Use SITE_URL's scheme and domain rather than the request's."""

    def get_urls(self, page=1, site=None, protocol=None):
        from django.conf import settings

        scheme, _, domain = settings.SITE_URL.partition("://")

        class _Site:
            pass

        s = _Site()
        s.domain = domain
        return super().get_urls(page=page, site=s, protocol=scheme)


class StaticSitemap(SiteSitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return ["web:home", "web:resume_checker", "web:job_list", "web:for_employers", "web:for_job_seekers",
                "web:how_scoring_works", "web:pricing", "web:about", "web:privacy", "web:terms"]

    def location(self, item):
        return reverse(item)


class JobSitemap(SiteSitemap):
    changefreq = "daily"
    priority = 0.9

    def items(self):
        from .views import open_jobs

        return open_jobs().order_by("-published_at")[:50000]

    def lastmod(self, job):
        return job.updated_at


class CompanySitemap(SiteSitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        from .views import open_jobs

        ids = open_jobs().values_list("organization_id", flat=True).distinct()
        return Organization.objects.filter(pk__in=ids)


class CitySitemap(SiteSitemap):
    changefreq = "daily"
    priority = 0.7

    def items(self):
        from .views import open_jobs

        return sorted({slugify(c) for c in open_jobs().exclude(city="").values_list("city", flat=True)} - {""})

    def location(self, slug):
        return reverse("web:jobs_in_city", args=[slug])


SITEMAPS = {"static": StaticSitemap, "jobs": JobSitemap, "companies": CompanySitemap, "cities": CitySitemap}
