"""Pembatas sederhana di memori (per proses). Cukup untuk satu server; pakai Redis bila banyak instans."""
import time


class Throttle:
    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self._hits: dict[str, list[float]] = {}

    def _recent(self, key: str, now: float) -> list[float]:
        hits = [t for t in self._hits.get(key, []) if now - t < self.window]
        if hits:
            self._hits[key] = hits
        else:
            self._hits.pop(key, None)
        return hits

    def blocked(self, key: str, now: float | None = None) -> bool:
        return len(self._recent(key, now if now is not None else time.monotonic())) >= self.limit

    def hit(self, key: str, now: float | None = None) -> None:
        now = now if now is not None else time.monotonic()
        self._recent(key, now)
        self._hits.setdefault(key, []).append(now)
        if len(self._hits) > 5000:
            self._hits.clear()

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)