from django.contrib import admin
from django.contrib.sitemaps.views import index as sitemap_index
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.decorators.cache import cache_page

from apps.web.sitemaps import SITEMAPS

admin.site.site_header = "UnrealIQ Hire administration"
admin.site.site_title = "UnrealIQ Hire admin"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("sitemap.xml", cache_page(3600)(sitemap_index), {"sitemaps": SITEMAPS,
                                                          "sitemap_url_name": "sitemap_section"}),
    path("sitemap-<section>.xml", cache_page(3600)(sitemap), {"sitemaps": SITEMAPS}, name="sitemap_section"),
    path("accounts/", include("apps.accounts.urls")),
    path("", include("apps.ats.urls")),
    path("", include("apps.web.urls")),
]
