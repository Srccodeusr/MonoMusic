"""Cache + rate-limit backend. In-memory by default, Redis automatically when REDIS_URL is set."""
import json, threading, time

class MemoryCache:
    def __init__(self): self._d, self._l = {}, threading.Lock()
    def _gc(self):
        if len(self._d) > 50000:
            now = time.time()
            for k in [k for k, (_, e) in self._d.items() if e < now]: self._d.pop(k, None)
    def get(self, k):
        with self._l:
            v = self._d.get(k)
            if v and v[1] > time.time(): return v[0]
            self._d.pop(k, None)
    def set(self, k, v, ttl):
        with self._l: self._gc(); self._d[k] = (v, time.time() + ttl)
    def incr(self, k, ttl):
        with self._l:
            v = self._d.get(k)
            live = v and v[1] > time.time()
            n = (v[0] + 1) if live else 1
            self._d[k] = (n, v[1] if live else time.time() + ttl)
            return n
    def delete(self, k):
        with self._l: self._d.pop(k, None)

class RedisCache:
    def __init__(self, url):
        import redis
        self.r = redis.Redis.from_url(url, decode_responses=True, socket_timeout=2)
    def get(self, k):
        v = self.r.get("ym:" + k); return json.loads(v) if v else None
    def set(self, k, v, ttl): self.r.setex("ym:" + k, ttl, json.dumps(v))
    def incr(self, k, ttl):
        p = self.r.pipeline(); p.incr("ym:" + k); p.expire("ym:" + k, ttl, nx=True); return p.execute()[0]
    def delete(self, k): self.r.delete("ym:" + k)

def make_cache(url=""):
    if url:
        try:
            c = RedisCache(url); c.r.ping(); return c
        except Exception as e:
            print(f"[ym] Redis unavailable ({e}); using in-memory cache", flush=True)
    return MemoryCache()

def allow(cache, key: str, limit: int, window: int) -> bool:
    """Fixed-window limiter. `key` already contains scope + client."""
    return cache.incr(f"rl:{key}:{int(time.time() // window)}", window * 2) <= limit
