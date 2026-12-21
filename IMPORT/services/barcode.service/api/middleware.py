from starlette.middleware.base import BaseHTTPMiddleware
from uuid import uuid4
import time
from .loggingconfig import logger


class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = str(uuid4())
        start_time = time.time()

        # ✅ Log incoming request
        logger.info(
            f"[{request_id}] REQUEST {request.method} {request.url} "
            f"query={dict(request.query_params)}"
        )

        try:
            response = await call_next(request)

            duration = round((time.time() - start_time) * 1000, 2)

            # ✅ Log response
            logger.info(
                f"[{request_id}] RESPONSE {response.status_code} "
                f"time={duration}ms"
            )

            # Attach request ID to response headers
            response.headers["X-Request-ID"] = request_id

            return response

        except Exception as e:
            duration = round((time.time() - start_time) * 1000, 2)

            # ✅ Log exception
            logger.error(
                f"[{request_id}] ERROR {str(e)} time={duration}ms",
                exc_info=True
            )

            raise
