# =============================================================================
# OWNER: M3 (Integration / QA)
# File:  sms_app/context_processors.py
# What:  Adds `textbee_connected` (True/False) to every page so the navbar
#        can show a green or red dot. The check is cached for 60 seconds so
#        we do not call TextBee on every page load.
# =============================================================================

from django.core.cache import cache

from .services import textbee

CACHE_KEY = "textbee_connected"
CACHE_SECONDS = 60


def textbee_status(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}

    connected = cache.get(CACHE_KEY)
    if connected is None:
        connected = textbee.check_connection()
        cache.set(CACHE_KEY, connected, CACHE_SECONDS)
    return {"textbee_connected": connected}
