from django import template

from apps.web.seo import to_jsonld

register = template.Library()


@register.filter
def jsonld(value):
    return to_jsonld(value)


@register.filter
def pct(value):
    """0..1 float -> integer percent."""
    try:
        return int(round(float(value) * 100))
    except (TypeError, ValueError):
        return 0


@register.filter
def status_pill(status):
    return {"matched": "pill-ok", "listed": "pill-brand", "implied": "pill-warn",
            "missing": "pill-bad", "pass": "pill-ok", "warn": "pill-warn", "fail": "pill-bad"}.get(status, "")


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key, 0)
    except AttributeError:
        return 0


@register.simple_tag(takes_context=True)
def query_with(context, **kwargs):
    """Current query string with some parameters replaced."""
    params = context["request"].GET.copy()
    for k, v in kwargs.items():
        if v in (None, ""):
            params.pop(k, None)
        else:
            params[k] = v
    params.pop("page", None) if "page" not in kwargs else None
    encoded = params.urlencode()
    return f"?{encoded}" if encoded else "?"
