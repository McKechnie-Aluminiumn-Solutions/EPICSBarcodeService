from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from io import BytesIO
from .services.barcode_service import generate
from workers.taskrouter import submit_task
from .loggingconfig import logger
from .cache import cache
import redis
from workers.celeryapp import USE_CELERY

router = APIRouter()

router = APIRouter()

def check_redis():
    try:

        r = redis.Redis(
            host="localhost",
            port=6379,
            socket_connect_timeout=0.2,  # ✅ fast timeout
            socket_timeout=0.2
        )

        r.ping()
        return True
    except:
        return False

@router.get("/health")
def health():
    redis_ok = check_redis()

    return {
        "api": "ok",
        "redis": redis_ok,
        "celery": USE_CELERY,
        "mode": "full" if redis_ok else "degraded"
    }


@router.get("/generate")
def generate_barcode(data: str, type: str = "code128"):
    logger.info(f"Generating barcode type={type} data={data}")

    image = generate(data, type)

    logger.info(f"Generated barcode successfully")

    return StreamingResponse(BytesIO(image), media_type="image/png")


@router.post("/generate_async")
def generate_async(data: str, type: str = "code128"):
    logger.info(f"Submitting async job type={type}")

    result = submit_task(data, type)

    logger.info(f"Async submission result={result}")

    return result
    

# --------------------------
# Flush cache endpoint
# --------------------------
@router.post("/cache/flush")
def flush_cache():
    logger.warning("API request: flush cache")

    cache.clear()

    return {
        "status": "success",
        "message": "Cache cleared"
    }
@router.get("/cache/stats")
def cache_stats():
    return {
        "entries": len(cache.cache)
    }