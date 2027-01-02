"""Short-lived, in-memory cache for Overpass place lookups (step 25).

Why: public Overpass servers often take 30-60 s. People search again from
nearly the same spot (pull-to-refresh, changing interests, reopening the
app), and the places around a point don't change minute to minute.

How:
- Snap the point to a ~110 m grid (3 decimal places of lat/lon), so tiny
  GPS jitter still hits the same entry.
- Because snapping moves the centre up to ~80 m, fetch a slightly WIDER
  radius (radius + GRID_MARGIN_M). The router then drops places outside
  the user's real radius, so results stay correct.
- Entries expire after TTL_SECONDS. Oldest entries are dropped when full.
- Failures are never cached, so a busy Overpass is retried next time.

Privacy: memory only (gone on restart), coarse grid cells, nothing logged,
not tied to any user. Matches the "short-lived in-memory cache" rule.
"""

import math
import threading
import time
from collections import OrderedDict
from concurrent.futures import Future
from copy import deepcopy
from typing import Callable

from services.places_provider import fetch_places_with_backup

GRID_DECIMALS = 3          # 0.001 deg lat ~ 111 m
GRID_MARGIN_M = 100        # covers the ~80 m max shift from snapping
TTL_SECONDS = 10 * 60      # places rarely change within 10 minutes
MAX_ENTRIES = 256          # small, bounded memory use

Fetcher = Callable[[float, float, int], list[dict]]


class PlaceCache:
    def __init__(self, fetch: Fetcher, ttl_seconds: float = TTL_SECONDS,
                 max_entries: int = MAX_ENTRIES,
                 clock: Callable[[], float] = time.monotonic):
        if not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be finite and positive")
        if max_entries < 1:
            raise ValueError("max_entries must be positive")
        self._fetch = fetch
        self._ttl = ttl_seconds
        self._max = max_entries
        self._clock = clock
        self._entries: OrderedDict[tuple, tuple[float, list[dict]]] = OrderedDict()
        self._pending: dict[tuple, Future[list[dict]]] = {}
        self._lock = threading.Lock()   # FastAPI runs sync routes in threads

    def __len__(self) -> int:
        return len(self._entries)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            # Existing callers can finish, but their work cannot repopulate the cache.
            self._pending.clear()

    def get(self, lat: float, lon: float, radius_m: int) -> list[dict]:
        """Places around (lat, lon), from cache if fresh, else fetched.

        Raises whatever the fetcher raises (e.g. OverpassUnavailable).
        """
        snap_lat = round(lat, GRID_DECIMALS)
        snap_lon = round(lon, GRID_DECIMALS)
        key = (snap_lat, snap_lon, radius_m)

        with self._lock:
            now = self._clock()
            hit = self._entries.get(key)
            if hit is not None and now - hit[0] < self._ttl:
                self._entries.move_to_end(key)
                return deepcopy(hit[1])
            self._entries.pop(key, None)

            pending = self._pending.get(key)
            owner = pending is None
            if pending is None:
                pending = self._pending[key] = Future()

        # Never block a different grid cell while waiting for the provider.
        if not owner:
            return deepcopy(pending.result())

        try:
            places = deepcopy(self._fetch(snap_lat, snap_lon, radius_m + GRID_MARGIN_M))
            with self._lock:
                if self._pending.get(key) is pending:
                    self._entries[key] = (self._clock(), places)
                    self._entries.move_to_end(key)
                    while len(self._entries) > self._max:
                        self._entries.popitem(last=False)
                    del self._pending[key]
        except BaseException as exc:
            with self._lock:
                if self._pending.get(key) is pending:
                    del self._pending[key]
            pending.set_exception(exc)
            raise
        pending.set_result(places)
        return deepcopy(places)


# One shared cache for the running server.
# Overpass first, Geoapify backup (step 26); failures still aren't cached.
place_cache = PlaceCache(fetch_places_with_backup)


def cached_fetch_places(lat: float, lon: float, radius_m: int) -> list[dict]:
    return place_cache.get(lat, lon, radius_m)
