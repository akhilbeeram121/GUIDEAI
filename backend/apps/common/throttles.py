from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle


class AuthRateThrottle(SimpleRateThrottle):
    """Throttle login/registration attempts per client IP (brute-force protection)."""

    scope = "auth"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class AuthLoginThrottle(AuthRateThrottle):
    scope = "auth_login"


class AuthRegisterThrottle(AuthRateThrottle):
    scope = "auth_register"


class UserScopedThrottle(ScopedRateThrottle):
    """Scoped throttle keyed by authenticated user (expensive LLM/search endpoints, PRD §21)."""
