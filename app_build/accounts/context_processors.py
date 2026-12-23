from django.conf import settings


def oauth_providers(_request) -> dict[str, bool]:
    """Expose OAuth provider availability flags to templates."""
    return {
        "GOOGLE_OAUTH_ENABLED": bool(getattr(settings, "GOOGLE_OAUTH_ENABLED", False)),
        "GITHUB_OAUTH_ENABLED": bool(getattr(settings, "GITHUB_OAUTH_ENABLED", False)),
    }
