from django.conf import settings


def site(request):
    return {
        "BRAND_NAME": settings.BRAND_NAME,
        "COMPANY_NAME": settings.COMPANY_NAME,
        "SITE_URL": settings.SITE_URL,
        "SUPPORT_EMAIL": settings.SUPPORT_EMAIL,
        "canonical_url": settings.SITE_URL + request.path,
    }
