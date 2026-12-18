"""Probe: which Workers AI chat models answer today, through our AI Gateway.

The model catalogue in Cloudflare's documentation keeps models after they are retired (glm-5.3-flash
was listed on 18.12.2026 and answered HTTP 410). So this asks the gateway for its model list, then sends
each Workers AI model one tiny chat request and reports what it answered: 200 (available), 410 (retired)
or another status (often: not a chat model). The collector's two models come first.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=models (manual only). A few tokens per
model: well under a cent in all.

Env: CF_ACCOUNT_ID, CF_AIG_TOKEN, REPORT_MD.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))
import ai  # noqa: E402

GATEWAY = "default"
UA = "swiss-cyber-watch-collector"  # Python's default User-Agent is refused (Cloudflare error 1010)


def request(url: str, headers: dict, body: dict | None = None, timeout: int = 60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json", "User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(errors="replace")
        try:
            return exc.code, json.loads(text)
        except ValueError:
            return exc.code, {"raw": text[:200]}
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return 0, {"raw": type(exc).__name__}


def listed_models(base: str, auth: dict) -> tuple[list[dict], str]:
    """The gateway's model list (OpenAI-compatible /models): the Workers AI ones, with their prices."""
    status, data = request(f"{base}/compat/v1/models", auth)
    if status != 200:
        return [], f"model list: HTTP {status} {json.dumps(data)[:200]}"
    rows = data.get("data") if isinstance(data, dict) else data
    out = []
    for row in rows or []:
        mid = str(row.get("id", ""))
        if "@cf/" not in mid:
            continue
        out.append({"id": mid[mid.index("@cf/"):], "row": row})
    return out, f"model list: {len(rows or [])} models, {len(out)} on Workers AI"


def ping(base: str, auth: dict, model: str) -> str:
    body = {"model": model, "max_tokens": 16, "messages": [{"role": "user", "content": "Reply with: ok"}]}
    status, data = request(f"{base}/workers-ai/v1/chat/completions", auth, body)
    if status == 200:
        return "200 available"
    detail = json.dumps(data)[:120].replace("|", "/")
    return f"{status} {'retired' if status == 410 else detail}"


def price(row: dict) -> str:
    """Whatever price fields the list gives, as they are (no conversion)."""
    keys = [k for k in row if any(w in k.lower() for w in ("price", "cost", "pricing"))]
    return "; ".join(f"{k}: {json.dumps(row[k])[:80]}" for k in keys) or "—"


def main() -> int:
    account, token = os.environ["CF_ACCOUNT_ID"], os.environ.get("CF_AIG_TOKEN")
    if not token:
        print("CF_AIG_TOKEN missing")
        return 1
    auth = {"cf-aig-authorization": f"Bearer {token}"}
    base = f"https://gateway.ai.cloudflare.com/v1/{account}/{GATEWAY}"
    models, note = listed_models(base, auth)
    ours = list(ai.UNIFIED_MODELS)
    names = ours + sorted({m["id"] for m in models} - set(ours))
    rows = {m["id"]: m["row"] for m in models}
    lines = ["# Workers AI models: which answer today", "", f"Gateway {GATEWAY}. {note}.", "",
             "| Model | Answer | Price fields from the list |", "|---|---|---|"]
    available = 0
    for name in names:
        result = ping(base, auth, name)
        available += result.startswith("200")
        mark = " (ours)" if name in ours else ""
        lines.append(f"| `{name}`{mark} | {result} | {price(rows.get(name, {}))} |")
    lines += ["", f"{available} of {len(names)} answered a chat request."]
    report = "\n".join(lines) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
