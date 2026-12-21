import redis
from celery import Celery
import logging

logger = logging.getLogger("barcode_api")

def redis_available():
    try:
        r = redis.Redis(host="localhost", port=6379)
        r.ping()
        return True
    except:
        return False


if redis_available():
    celeryapp = Celery(
        "barcode_tasks",
        broker="redis://localhost:6379/0",
        backend="redis://localhost:6379/0",
    )
    USE_CELERY = True
    logger.info("✅ Celery + Redis enabled")
else:
    celeryapp = None
    USE_CELERY = False
    logger.warning("⚠️ Running in fallback mode (no Redis)")