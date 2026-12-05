"""Disposable Redis views, protected against late cache writers."""

import json

import redis


class RedisCache:
    def __init__(self, url: str, *, ttl: int = 60):
        self.client = redis.Redis.from_url(
            url, decode_responses=True, socket_connect_timeout=0.5, socket_timeout=0.5,
        )
        self.ttl = ttl

    def read(self, source: str, sequence: int) -> dict | None:
        try:
            payload = self.client.get(f"arbedge:{source}:current")
            value = json.loads(payload) if payload else None
            return value if value and value.get("sequence") == sequence else None
        except (redis.RedisError, ValueError):
            return None

    def write(self, source: str, value: dict) -> None:
        script = """
        local prior = redis.call('GET', KEYS[1])
        if prior and cjson.decode(prior).sequence > tonumber(ARGV[1]) then return 0 end
        redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
        return 1
        """
        try:
            self.client.eval(script, 1, f"arbedge:{source}:current",
                             value["sequence"], json.dumps(value), self.ttl)
        except redis.RedisError:
            pass

    def healthy(self) -> bool:
        try:
            return bool(self.client.ping())
        except redis.RedisError:
            return False
