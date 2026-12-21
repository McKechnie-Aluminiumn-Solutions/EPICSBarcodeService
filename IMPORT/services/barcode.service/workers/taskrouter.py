from .celeryapp import celeryapp, USE_CELERY
from api.services.barcode_service import generate
import base64


def submit_task(data, barcode_type):
    if USE_CELERY:
        from .tasks import async_generate
        task = async_generate.delay(data, barcode_type)
        return {"mode": "async", "task_id": task.id}

    # Fallback: run inline
    image = generate(data, barcode_type)
    encoded = base64.b64encode(image).decode()

    return {
        "mode": "sync_fallback",
        "result": encoded
    }
