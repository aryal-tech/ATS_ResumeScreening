from celery import shared_task

from .models import Application


@shared_task(ignore_result=True)
def process_application(application_id: int) -> None:
    from .services import score_application

    app = Application.objects.select_related("job", "resume").filter(pk=application_id).first()
    if app:
        score_application(app)


@shared_task(ignore_result=True)
def rescore_job(job_id: int) -> None:
    """Re-score every application after a job's requirements change."""
    from .services import score_application

    for app in Application.objects.select_related("job", "resume").filter(job_id=job_id):
        score_application(app, count_in_corpus=False)


def enqueue(application_ids):
    for pk in application_ids:
        process_application.delay(pk)
