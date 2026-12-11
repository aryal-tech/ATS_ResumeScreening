from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.urls import reverse
from django.utils.crypto import get_random_string
from django.utils.text import slugify


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create_user(email, password, **extra)


class Organization(models.Model):
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    website = models.URLField(blank=True)
    about = models.TextField(blank=True, help_text="Shown on your public careers page.")
    industry = models.CharField(max_length=120, blank=True)
    city = models.CharField(max_length=120, blank=True)
    country = models.CharField(max_length=2, default="NP")
    blind_screening = models.BooleanField(
        default=False, help_text="Hide names, contact details and personal attributes when reviewing candidates."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name)[:150] or "company"
            slug = base
            while Organization.objects.filter(slug=slug).exists():
                slug = f"{base}-{get_random_string(4).lower()}"
            self.slug = slug
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("web:company", args=[self.slug])

    @property
    def initials(self):
        return "".join(w[0] for w in self.name.split()[:2]).upper() or "?"


class User(AbstractUser):
    CANDIDATE = "candidate"
    RECRUITER = "recruiter"
    ACCOUNT_TYPES = [(CANDIDATE, "Job seeker"), (RECRUITER, "Employer / recruiter")]
    OWNER = "owner"
    MEMBER = "member"
    ORG_ROLES = [(OWNER, "Owner"), (MEMBER, "Member")]

    username = None
    email = models.EmailField("email address", unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=32, blank=True)
    account_type = models.CharField(max_length=16, choices=ACCOUNT_TYPES, default=CANDIDATE)
    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="members")
    org_role = models.CharField(max_length=16, choices=ORG_ROLES, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]
    objects = UserManager()

    def __str__(self):
        return self.email

    @property
    def is_recruiter(self):
        return self.account_type == self.RECRUITER and self.organization_id is not None

    @property
    def is_candidate(self):
        return self.account_type == self.CANDIDATE

    def get_full_name(self):
        return self.full_name or self.email

    def get_short_name(self):
        return (self.full_name or self.email).split()[0]
