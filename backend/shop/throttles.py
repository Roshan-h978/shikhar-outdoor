"""General request-rate limits, counted in the server's memory.

These two only stop floods (120 requests a minute per visitor, 600 per
signed-in user). Counting them in the database cost 12 queries on every
request, about 2 seconds while the API and database sit in different regions.

The limits that guard accounts stay in the database cache, shared and kept
across restarts: sign-in, sign-up, 2-step codes, checkout and support
(ScopedRateThrottle), plus the login lockout and 2-step failure counts.

The server runs as one process with threads (render.yaml, Dockerfile), so
every request sees the same counters.
"""
from django.core.cache import caches
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AnonFloodThrottle(AnonRateThrottle):
    cache = caches["throttle"]


class UserFloodThrottle(UserRateThrottle):
    cache = caches["throttle"]
