from .celeryapp import celeryapp, USE_CELERY
from api.services.barcode_service import generate
import base64

# ✅ Safe decorator
def task_decorator(func):
    if USE_CELERY:
        return celery_app.task(func)
    return func


@task_decorator
def async_generate(data, barcode_type):
    image = generate(data, barcode_type)
    return base64.b64encode(image).decode()