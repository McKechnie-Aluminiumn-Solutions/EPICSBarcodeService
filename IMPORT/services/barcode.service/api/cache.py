import redis
from cachetools import TTLCache
from .loggingconfig import logger

class CacheManager:
    def __init__(self):
        self.use_redis = False
        self.memory_cache = TTLCache(maxsize=1000, ttl=3600)

        try:
            self.redis = redis.Redis(host="localhost", port=6379)
            self.redis.ping()
            self.use_redis = True
        except Exception:
            self.redis = None
            self.use_redis = False

    def get(self, key):
        if self.use_redis:
            value = self.redis.get(key)
        else:
            value = self.memory_cache.get(key)
        
        if value:
            logger.info(f"CACHE HIT key={key}")
        else:
            logger.info(f"CACHE MISS key={key}")

        return value

    def set(self, key, value, ttl=3600):
        if self.use_redis:
            self.redis.setex(key, ttl, value)
        else:
            self.memory_cache[key] = value


cache = CacheManager()