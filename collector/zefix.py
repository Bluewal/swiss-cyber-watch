"""Is an organisation really based where the AI model says? Asked of the commercial register (Zefix, Federal Office of
Justice; an account of their REST API: ZEFIX_USER, ZEFIX_PASSWORD), one organisation at a time.

Strict: only companies whose name is the organisation's, legal or generic words aside ("Visilab" / "VisilabGroup SA", not
"Visilab Sion SA"), and the exact municipality ("Visilab Zürich AG", 12 km away, would have confirmed Dietikon). Tried on
23.12.2026 on 168 organisations, with the register's open data: 7 right seats of 101 refused, 0.4 % of the wrong ones
accepted, 67 organisations not found (hospitals, schools, initials). Not found says nothing: it is not a refusal."""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

from common import TIMEOUT, USER_AGENT, FeedError, fold
from stories import _joined, org_key

API = "https://www.zefix.admin.ch/ZefixPublicREST/api/v1/company/search"
GENERIC = frozenset(fold(w) for w in (
    "ag sa holding group gruppe groupe genossenschaft gmbh schweiz suisse switzerland versicherungen versicherung assurances "
    "services management bund societe cooperative network informatik research software stiftung fondation").split())
SUFFIXES = ("", "group", "gruppe", "holding")


def account() -> str | None:
    """The Authorization header, None without the two secrets."""
    user, password = os.environ.get("ZEFIX_USER", "").strip(), os.environ.get("ZEFIX_PASSWORD", "").strip()
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode() if user and password else None


def search(name: str, auth: str) -> list[dict]:
    """The companies in activity found under a name."""
    request = urllib.request.Request(API, data=json.dumps({"name": name, "activeOnly": True}).encode(), method="POST", headers={
        "User-Agent": USER_AGENT, "Accept": "application/json", "Content-Type": "application/json", "Authorization": auth})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            found = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:  # nothing under this name
            return []
        raise FeedError(f"HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise FeedError(type(exc).__name__) from None
    return [c for c in found if isinstance(c, dict)] if isinstance(found, list) else []


def same_company(organisation: str, company: str) -> bool:
    key, words = org_key(organisation), org_key(company)
    if not key:
        return False
    if key <= words and not (words - key) - GENERIC:
        return True
    own = words - GENERIC
    return len(own) == 1 and next(iter(own)) in {joined + end for joined in _joined(key) for end in SUFFIXES}


def town(name: str) -> str:
    """One way to write a municipality: "Biel/Bienne", "Renens (VD)" -> biel, renens."""
    return fold(name or "").split(" (")[0].split("/")[0].strip()


def seats(organisation: str, companies: list[dict]) -> dict[str, str]:
    """The municipalities where a company of this name is based, each with the company's name."""
    return {c["legalSeat"]: c["name"] for c in companies
            if c.get("legalSeat") and same_company(organisation, c.get("name") or "")}
