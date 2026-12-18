from rest_framework.authentication import SessionAuthentication


class SessionAuthentication401(SessionAuthentication):
    """Session authentication that reports unauthenticated requests as HTTP 401.

    DRF returns 403 for unauthenticated requests when the authenticator provides no
    ``WWW-Authenticate`` challenge. PRD §18.3 requires 401, so we provide one.
    CSRF enforcement for authenticated unsafe requests is inherited unchanged.
    """

    def authenticate_header(self, request):
        return 'Session realm="guidai"'
