"""Probe: can the AI Gateway token alone (CF_AIG_TOKEN, permission "AI Gateway Run" only) reach the
collector's main model, paid by Unified Billing? If so, the collector no longer needs a token with the
"Workers AI" permission, whose direct calls have no spending cap.

Changes nothing. Run by .github/workflows/ai-eval.yml with test=gateway-auth (manual only). Sends one
tiny request per way of calling, and reports the HTTP status and the start of the answer.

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

MODEL = ai.UNIFIED_MODELS[0]
GATEWAY = os.environ.get("CF_AIG_GATEWAY") or "default"


def call(url: str, headers: dict, model: str) -> str:
    body = {"model": model, "max_tokens": 200, "reasoning_effort": "low",
            "messages": [{"role": "user", "content": 'Answer with JSON only: {"ok": true}'}]}
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json",
                                              # Python's default User-Agent is refused (Cloudflare error 1010)
                                              "User-Agent": "swiss-cyber-watch-collector", **headers})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.loads(response.read())
            text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            return f"HTTP {response.status}: answer {text.strip()[:60]!r}"
    except urllib.error.HTTPError as exc:
        return f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:200]}"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return type(exc).__name__


def main() -> int:
    account, token = os.environ["CF_ACCOUNT_ID"], os.environ.get("CF_AIG_TOKEN")
    if not token:
        print("CF_AIG_TOKEN missing")
        return 1
    auth = {"cf-aig-authorization": f"Bearer {token}"}
    base = f"https://gateway.ai.cloudflare.com/v1/{account}/{GATEWAY}"
    tries = [
        ("Gateway, OpenAI-compatible endpoint", f"{base}/compat/chat/completions", auth, f"workers-ai/{MODEL}"),
        ("Gateway, Workers AI endpoint", f"{base}/workers-ai/v1/chat/completions", auth, MODEL),
        ("REST endpoint with this token (expected to fail)",
         f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions",
         {"Authorization": f"Bearer {token}", "cf-aig-gateway-id": GATEWAY}, MODEL),
    ]
    lines = ["# AI Gateway token alone: probe", "", f"Model {MODEL}, gateway {GATEWAY}.", ""]
    for name, url, headers, model in tries:
        lines.append(f"- **{name}**: {call(url, headers, model)}")
    report = "\n".join(lines) + "\n"
    print(report)
    Path(os.environ["REPORT_MD"]).write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
