from django import forms
from django.contrib.auth import authenticate, password_validation

from .models import Organization, User


class SignupForm(forms.Form):
    account_type = forms.ChoiceField(choices=User.ACCOUNT_TYPES, widget=forms.RadioSelect,
                                     initial=User.CANDIDATE)
    full_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField()
    company_name = forms.CharField(max_length=160, required=False, label="Company name",
                                   help_text="Required for employer accounts.")
    password = forms.CharField(widget=forms.PasswordInput, min_length=8,
                               help_text="At least 8 characters; avoid common passwords.")
    accept_terms = forms.BooleanField(label="I agree to the Terms and Privacy Policy")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Log in instead.")
        return email

    def clean(self):
        data = super().clean()
        if data.get("account_type") == User.RECRUITER and not (data.get("company_name") or "").strip():
            self.add_error("company_name", "Enter your company name.")
        password = data.get("password")
        if password:
            probe = User(email=data.get("email", ""), full_name=data.get("full_name", ""))
            try:
                password_validation.validate_password(password, probe)
            except forms.ValidationError as exc:
                self.add_error("password", exc)
        return data

    def save(self) -> User:
        d = self.cleaned_data
        user = User.objects.create_user(email=d["email"], password=d["password"], full_name=d["full_name"].strip(),
                                        account_type=d["account_type"])
        if d["account_type"] == User.RECRUITER:
            org = Organization.objects.create(name=d["company_name"].strip())
            user.organization = org
            user.org_role = User.OWNER
            user.save(update_fields=["organization", "org_role"])
        return user


class LoginForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        email, password = data.get("email"), data.get("password")
        if email and password:
            self.user = authenticate(self.request, email=email.strip().lower(), password=password)
            if self.user is None:
                raise forms.ValidationError("Email or password is incorrect.")
        return data


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ["name", "website", "industry", "city", "country", "about", "blind_screening"]
        widgets = {"about": forms.Textarea(attrs={"rows": 5})}


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "phone"]
