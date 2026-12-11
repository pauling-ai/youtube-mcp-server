"""Client-side YouTube API quota tracking.

search.list and videos.insert each have their own bucket of 100 calls a day.
Every other method shares a pool of 10,000 units a day.
"""

from datetime import date


class QuotaExhaustedError(Exception):
    def __init__(self, used: int, limit: int):
        self.used = used
        self.limit = limit
        super().__init__(
            f"YouTube API quota exhausted: {used}/{limit} used today. "
            f"Resets at midnight Pacific Time."
        )


# Unit costs for the shared pool
QUOTA_COSTS = {
    "list": 1,
    "insert": 50,
    "update": 50,
    "delete": 50,
    "caption_insert": 400,
    "caption_update": 450,
    "thumbnail_set": 50,
}

# Operations with their own daily call limit
CALL_LIMITS = {"search": 100, "video_insert": 100}


class QuotaTracker:
    def __init__(self, daily_limit: int = 10_000):
        self.daily_limit = daily_limit
        self._reset(date.today())

    def _reset(self, today):
        self._used = 0
        self._calls = dict.fromkeys(CALL_LIMITS, 0)
        self._date = today

    def _reset_if_new_day(self):
        today = date.today()
        if today != self._date:
            self._reset(today)

    def consume(self, operation: str, count: int = 1):
        """Consume quota for an operation. Raises QuotaExhaustedError if exhausted."""
        self._reset_if_new_day()
        if operation in CALL_LIMITS:
            if self._calls[operation] + count > CALL_LIMITS[operation]:
                raise QuotaExhaustedError(self._calls[operation], CALL_LIMITS[operation])
            self._calls[operation] += count
            return
        cost = QUOTA_COSTS.get(operation, 1) * count
        if self._used + cost > self.daily_limit:
            raise QuotaExhaustedError(self._used, self.daily_limit)
        self._used += cost

    @property
    def used(self) -> int:
        self._reset_if_new_day()
        return self._used

    @property
    def remaining(self) -> int:
        self._reset_if_new_day()
        return self.daily_limit - self._used

    def status(self) -> dict:
        self._reset_if_new_day()
        return {
            "used": self._used,
            "remaining": self.remaining,
            "limit": self.daily_limit,
            "searches_used": self._calls["search"],
            "uploads_used": self._calls["video_insert"],
            "date": str(self._date),
        }
