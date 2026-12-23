import sys, urllib.parse, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"collector"))
import zefix
from common import USER_AGENT
q = zefix.QUERY.format(word="visilab", limit=50); one = " ".join(q.split())
def go(label, url, data=None, **h):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, "Accept": "application/sparql-results+json", **h}), timeout=60) as r: print("R|", label, r.status, r.read(200))
    except urllib.error.HTTPError as e: print("R|", label, e.code, e.read(300))
go("get", zefix.API + "?" + urllib.parse.urlencode({"query": q}))
go("get one line", zefix.API + "?" + urllib.parse.urlencode({"query": one}, quote_via=urllib.parse.quote))
go("post form", zefix.API, urllib.parse.urlencode({"query": q}).encode(), **{"Content-Type": "application/x-www-form-urlencoded"})
go("post raw", zefix.API, q.encode(), **{"Content-Type": "application/sparql-query"})
