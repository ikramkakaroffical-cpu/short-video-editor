"""Checks that a Claude API key works, before it is saved.

It asks Anthropic for its list of models. This is free and uses no tokens.
"""

from anthropic import (
    Anthropic,
    APIConnectionError,
    APIStatusError,
    AuthenticationError,
    PermissionDeniedError,
)


class KeyCheckError(Exception):
    """The key could not be confirmed. str(error) is safe to show the user."""

    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


def check_key(key: str, base_url: str | None = None) -> None:
    """Raise KeyCheckError if the key does not work. base_url is for tests."""
    client = Anthropic(api_key=key, base_url=base_url, max_retries=1, timeout=15)
    try:
        client.models.list(limit=1)
    except (AuthenticationError, PermissionDeniedError):
        raise KeyCheckError(
            "This key was not accepted by Anthropic. Please check it and try again.", 400
        ) from None
    except APIConnectionError:
        raise KeyCheckError(
            "Could not reach Anthropic to check the key. Please check your internet connection.",
            502,
        ) from None
    except APIStatusError:
        raise KeyCheckError(
            "Anthropic could not check the key right now. Please try again in a minute.", 502
        ) from None
