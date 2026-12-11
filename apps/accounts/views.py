from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.web.ratelimit import client_ip, hit_limit

from .forms import LoginForm, OrganizationForm, ProfileForm, SignupForm


def _safe_next(request):
    nxt = request.POST.get("next") or request.GET.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()},
                                               require_https=request.is_secure()):
        return nxt
    return None


def signup(request):
    if request.user.is_authenticated:
        return redirect("accounts:after_login")
    initial = {"account_type": request.GET.get("type", "candidate")}
    form = SignupForm(request.POST or None, initial=initial)
    if request.method == "POST":
        if hit_limit(f"signup:{client_ip(request)}", limit=10, window=3600):
            messages.error(request, "Too many sign-up attempts. Try again later.")
        elif form.is_valid():
            user = form.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, f"Welcome, {user.get_short_name()}!")
            return redirect(_safe_next(request) or "accounts:after_login")
    return render(request, "accounts/signup.html", {"form": form, "next": _safe_next(request) or ""})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:after_login")
    form = LoginForm(request, request.POST or None)
    if request.method == "POST":
        key = f"login:{client_ip(request)}:{(request.POST.get('email') or '').lower()}"
        if hit_limit(key, limit=8, window=900):
            messages.error(request, "Too many login attempts. Wait 15 minutes or reset your password.")
        elif form.is_valid():
            login(request, form.user)
            return redirect(_safe_next(request) or "accounts:after_login")
    return render(request, "accounts/login.html", {"form": form, "next": _safe_next(request) or ""})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("web:home")


@login_required
def after_login(request):
    if request.user.is_recruiter:
        return redirect("ats:dashboard")
    return redirect("ats:candidate_home")


@login_required
def settings_view(request):
    profile_form = ProfileForm(request.POST or None, instance=request.user, prefix="p")
    org_form = None
    if request.user.is_recruiter:
        org_form = OrganizationForm(request.POST or None, instance=request.user.organization, prefix="o")
    if request.method == "POST":
        forms_ok = profile_form.is_valid() and (org_form is None or org_form.is_valid())
        if forms_ok:
            profile_form.save()
            if org_form is not None:
                org_form.save()
            messages.success(request, "Settings saved.")
            return redirect("accounts:settings")
    return render(request, "accounts/settings.html", {"profile_form": profile_form, "org_form": org_form})
