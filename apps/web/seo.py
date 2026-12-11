"""Structured data (schema.org JSON-LD) builders."""
import json
from datetime import timedelta

from django.conf import settings
from django.utils.html import linebreaks
from django.utils.safestring import mark_safe


def to_jsonld(data) -> str:
    """Serialise for a <script type="application/ld+json"> block, safe against </script> injection."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return mark_safe(text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def organization_ld():
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": settings.COMPANY_NAME,
        "url": settings.SITE_URL,
        "logo": settings.SITE_URL + "/static/img/logo.png",
        "brand": {"@type": "Brand", "name": settings.BRAND_NAME},
    }


def website_ld():
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": settings.BRAND_NAME,
        "url": settings.SITE_URL,
        "potentialAction": {
            "@type": "SearchAction",
            "target": settings.SITE_URL + "/jobs/?q={search_term_string}",
            "query-input": "required name=search_term_string",
        },
    }


def software_ld():
    return {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": settings.BRAND_NAME,
        "applicationCategory": "BusinessApplication",
        "operatingSystem": "Web",
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "creator": {"@type": "Organization", "name": settings.COMPANY_NAME},
        "description": "Applicant tracking system with explainable AI resume screening and ranking.",
    }


def faq_ld(items):
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in items],
    }


def breadcrumbs_ld(items):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [{"@type": "ListItem", "position": i, "name": name, "item": settings.SITE_URL + url}
                            for i, (name, url) in enumerate(items, 1)],
    }


def job_posting_ld(job):
    """Google for Jobs structured data. https://developers.google.com/search/docs/appearance/structured-data/job-posting"""
    org = job.organization
    posted = job.published_at or job.created_at
    valid = job.valid_through or (posted + timedelta(days=60)).date()
    data = {
        "@context": "https://schema.org/",
        "@type": "JobPosting",
        "title": job.title,
        "description": str(linebreaks(job.description)),
        "identifier": {"@type": "PropertyValue", "name": org.name, "value": str(job.pk)},
        "datePosted": posted.date().isoformat(),
        "validThrough": f"{valid.isoformat()}T23:59",
        "employmentType": job.employment_type,
        "hiringOrganization": {"@type": "Organization", "name": org.name,
                               **({"sameAs": org.website} if org.website else {})},
        "directApply": True,
        "url": settings.SITE_URL + job.get_absolute_url(),
    }
    address = {"@type": "PostalAddress", "addressCountry": job.country}
    if job.city:
        address["addressLocality"] = job.city
    if job.workplace == "remote":
        data["jobLocationType"] = "TELECOMMUTE"
        data["applicantLocationRequirements"] = {"@type": "Country", "name": job.get_country_display()}
    else:
        data["jobLocation"] = {"@type": "Place", "address": address}
    if job.show_salary and (job.salary_min or job.salary_max):
        value = {"@type": "QuantitativeValue", "unitText": job.salary_period}
        if job.salary_min and job.salary_max:
            value.update(minValue=job.salary_min, maxValue=job.salary_max)
        else:
            value["value"] = job.salary_min or job.salary_max
        data["baseSalary"] = {"@type": "MonetaryAmount", "currency": job.salary_currency, "value": value}
    return data
