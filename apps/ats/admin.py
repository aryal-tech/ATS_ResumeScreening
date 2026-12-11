from django.contrib import admin

from .models import Application, Job, Note, Resume, StageEvent


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ["title", "organization", "status", "city", "published_at", "created_at"]
    list_filter = ["status", "employment_type", "country"]
    search_fields = ["title", "organization__name"]
    raw_id_fields = ["organization", "created_by"]


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ["id", "job", "name", "email", "score", "stage", "status", "source", "created_at"]
    list_filter = ["status", "stage", "source"]
    search_fields = ["name", "email", "job__title"]
    raw_id_fields = ["job", "resume", "candidate"]


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ["original_name", "owner", "organization", "size", "parse_error", "created_at"]
    search_fields = ["original_name", "sha256"]
    raw_id_fields = ["owner", "organization"]


admin.site.register(Note)
admin.site.register(StageEvent)
