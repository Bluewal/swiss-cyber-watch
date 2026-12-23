import json,sys;sys.path.insert(0,'collector')
from concurrent.futures import ThreadPoolExecutor
import zefix;from common import fetch
reg=json.load(open('site/data/register-2026.json'))['incidents']
def one(e):
    names=[e['org']]
    for n in names:
        try: return e,zefix.seats(n,fetch)
        except Exception as x: return e,'ERR '+str(x)[:60]
with ThreadPoolExecutor(3) as p:
    for e,t in p.map(one,[e for e in reg if e['org']]): print('R|',e['org'],'|',e['place'],e['canton'],'|',t)
