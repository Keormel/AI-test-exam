"""Interface language of the current request."""

from typing import Annotated

from fastapi import Depends, Request

LANGS = ("ro", "en", "ru")


def request_lang(request: Request) -> str:
    """?lang= wins, then the X-Relevo-Lang header the frontend sends on every call, then Romanian."""
    lang = request.query_params.get("lang") or request.headers.get("x-relevo-lang") or "ro"
    return lang if lang in LANGS else "ro"


ViewLang = Annotated[str, Depends(request_lang)]
