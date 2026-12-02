"""SpecStream from Python, standard library only: live web search, page extraction and ready-list datasets.

web_search and extract read SPECSTREAM_API_KEY; describe, sample and find_lists are free and need no key.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("SPECSTREAM_API_URL", "https://api.specstream.ai")
USER_AGENT = "specstream-slack-bot/1.0"


class SpecStreamError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _call(path: str, params: dict | None = None, body: dict | None = None, keyed: bool = True) -> dict:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if keyed:
        key = os.environ.get("SPECSTREAM_API_KEY", "")
        if not key:
            raise SpecStreamError(0, "missing_api_key", "The bot has no SPECSTREAM_API_KEY. Ask whoever runs it to set one.")
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    query = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v not in (None, "")})
    request = urllib.request.Request(f"{API}{path}{'?' + query if query else ''}", data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as error:
        try:
            detail = json.load(error)
        except ValueError:
            detail = {}
        finally:
            error.close()
        err = detail.get("error") if isinstance(detail.get("error"), dict) else {}
        raise SpecStreamError(error.code, str(err.get("code") or "error"), str(err.get("message") or error.reason)) from None
    except urllib.error.URLError as error:
        raise SpecStreamError(0, "unreachable", f"SpecStream could not be reached ({error.reason}).") from None


def web_search(q: str, fast: bool = True) -> dict:
    """POST /v1/web-search: the answer with its page when the pages print one, and the ranked sources.
    $1 per 1,000 searches with fast=True, $5 per 1,000 otherwise."""
    return _call("/v1/web-search", body={"q": q, **({"speed": "fast"} if fast else {})})["data"]


def extract(url: str) -> dict:
    """POST /v1/extract: one page's main text as Markdown, $0.80 per 1,000 pages."""
    results = _call("/v1/extract", body={"urls": [url], "format": "markdown"})["data"].get("results") or []
    return results[0] if results else {}


def describe(page: str) -> dict:
    """A ready list's title, rows, columns, period and price. Free."""
    return _call("/v1/data/lists", {"page": page}, keyed=False)


def sample(page: str) -> dict:
    """The 10 newest rows of a ready list, each with its source. Free."""
    return _call("/v1/data/lists/sample", {"page": page}, keyed=False)


def find_lists(q: str, limit: int = 8) -> list[dict]:
    """Ready lists whose title matches q, largest first. Free."""
    return _call("/v1/data/lists/search", {"q": q, "limit": limit}, keyed=False).get("lists") or []
