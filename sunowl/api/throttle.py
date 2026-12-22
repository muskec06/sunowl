"""Failed password attempts, limited per account + client address (D-102).

Not a plain account lock: anyone knowing an operator's e-mail could then lock them out of the plant. In memory,
because the API is a single process; a restart only forgets the counters.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable

WINDOW_S = 15 * 60
PER_ACCOUNT = 5  # same account from the same address
PER_ADDRESS = 30  # any accounts from one address
MAX_KEYS = 20_000


class Throttle:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}

    def _recent(self, key: str, now: float) -> deque[float]:
        q = self._hits.get(key) or deque[float]()
        while q and q[0] <= now - WINDOW_S:
            q.popleft()
        return q

    def attempt(self, account: str, address: str | None) -> bool:
        """Count an attempt before the password is checked (parallel guesses cannot slip through); False = refused."""
        now = self._clock()
        if len(self._hits) > MAX_KEYS:
            self._hits = {k: q for k in list(self._hits) if (q := self._recent(k, now))}
        pairs = ((f"a|{account}|{address}", PER_ACCOUNT), (f"i|{address}", PER_ADDRESS))
        queues = [(k, self._recent(k, now), limit) for k, limit in pairs]
        if any(len(q) >= limit for _, q, limit in queues):
            return False
        for k, q, _ in queues:
            q.append(now)
            self._hits[k] = q
        return True

    def first_refusal(self, account: str, address: str | None) -> bool:
        """True once per window: a running attack must not fill the append-only audit log."""
        now, key = self._clock(), f"n|{account}|{address}"
        if self._recent(key, now):
            return False
        self._hits[key] = deque([now])
        return True

    def success(self, account: str, address: str | None) -> None:
        """A correct password clears the account's failures and does not count against the address."""
        self._hits.pop(f"a|{account}|{address}", None)
        if q := self._hits.get(f"i|{address}"):
            q.pop()
