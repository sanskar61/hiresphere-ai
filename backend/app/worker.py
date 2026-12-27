from celery import Celery

from app.core.config import get_settings

celery_app = Celery("hiresphere", broker=get_settings().redis_url)
celery_app.conf.task_serializer = "json"
celery_app.conf.accept_content = ["json"]
celery_app.conf.result_serializer = "json"


@celery_app.task(name="hiresphere.health_check")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
