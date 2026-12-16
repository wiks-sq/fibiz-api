#!/usr/bin/env python3
"""FiBiz API: Finnish company lookup (PRH open data) + Y-tunnus/IBAN/viite/hetu validators. Stdlib. 127.0.0.1:8101 at /fiapi/."""
import json, os, re, time, threading, urllib.request, urllib.parse, sqlite3
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = open(os.path.join(HERE, "index.html"), "rb").read()
FREE_PER_DAY = 100
DB = os.environ.get("DB", os.path.join(HERE, "usage.sqlite"))
with sqlite3.connect(DB) as c: c.execute("create table if not exists u(ip text, day text, n int, primary key(ip,day))")
cache = {}; lock = threading.Lock()

def ytunnus_ok(s):
    m = re.fullmatch(r"(\d{7})-?(\d)", s.strip())
    if not m: return False
    w = [7, 9, 10, 5, 8, 4, 2]; t = sum(int(a) * b for a, b in zip(m[1], w)) % 11
    chk = 0 if t == 0 else 11 - t
    return chk != 10 and chk == int(m[2])
def iban_ok(s):
    s = re.sub(r"\s", "", s).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s): return False
    r = s[4:] + s[:4]; return int("".join(str(int(ch, 36)) for ch in r)) % 97 == 1
def viite_ok(s):
    s = re.sub(r"\s", "", s)
    if not re.fullmatch(r"\d{4,20}", s): return False
    w = [7, 3, 1]; t = sum(int(d) * w[i % 3] for i, d in enumerate(reversed(s[:-1])))
    return (10 - t % 10) % 10 == int(s[-1])
def hetu_ok(s):
    m = re.fullmatch(r"(\d{2})(\d{2})(\d{2})([-+ABCDEFUVWXY])(\d{3})([0-9A-Y])", s.strip().upper())
    if not m: return False
    d, mo, y, cent, n, chk = m.groups()
    if not (1 <= int(mo) <= 12 and 1 <= int(d) <= 31): return False
    return "0123456789ABCDEFHJKLMNPRSTUVWXY"[int(d + mo + y + n) % 31] == chk
def lookup(bid):
    bid = bid.strip()
    if not ytunnus_ok(bid): return 400, {"error": "invalid Y-tunnus (checksum failed)", "valid": False}
    if "-" not in bid: bid = bid[:7] + "-" + bid[7]
    c = cache.get(bid)
    if c and c[0] > time.time(): return 200, c[1]
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(
            "https://avoindata.prh.fi/opendata-ytj-api/v3/companies?businessId=" + bid, headers={"Accept": "application/json"}), timeout=10))
    except Exception: return 502, {"error": "upstream PRH unavailable, retry"}
    if not r.get("companies"): return 404, {"error": "no company with this Y-tunnus", "valid": True}
    co = r["companies"][0]
    cur = lambda lst: next((x for x in lst if not x.get("endDate")), lst[0] if lst else None) if lst else None
    nm = cur(co.get("names", [])); form = cur(co.get("companyForms", [])); ad = cur(co.get("addresses", []))
    desc = lambda d: next((x["description"] for x in (d or []) if x.get("languageCode") == "3"), (d or [{}])[0].get("description")) if d else None
    out = {"business_id": bid, "name": nm and nm["name"], "registered": co.get("businessId", {}).get("registrationDate"),
           "company_form": form and desc(form.get("descriptions")), "status": co.get("status"),
           "vat_eu_id": "FI" + bid.replace("-", ""), "eu_id": (co.get("euId") or {}).get("value"),
           "main_business_line": desc((co.get("mainBusinessLine") or {}).get("descriptions")),
           "website": (co.get("website") or {}).get("url"),
           "address": ad and {k: ad.get(k) for k in ("street", "buildingNumber", "postCode")} | {"city": next((x["city"] for x in ad.get("postOffices", []) if x.get("languageCode") == "1"), None)},
           "source": "PRH open data (CC BY 4.0)"}
    cache[bid] = (time.time() + 3600, out)
    if len(cache) > 5000: cache.clear()
    return 200, out
def ip_of(h): return h.headers.get("X-Forwarded-For", h.client_address[0]).split(",")[-1].strip()
def allow(ip):
    day = time.strftime("%Y-%m-%d", time.gmtime())
    with lock, sqlite3.connect(DB) as c:
        c.execute("create table if not exists d(day text primary key, ips int, n int)")
        c.execute("insert or replace into d select day,count(*),sum(n) from u where day<>? group by day", (day,))
        c.execute("delete from u where day<>?", (day,))
        c.execute("insert into u values(?,?,1) on conflict(ip,day) do update set n=n+1", (ip, day))
        return c.execute("select n from u where ip=? and day=?", (ip, day)).fetchone()[0] <= FREE_PER_DAY
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ct="application/json"):
        if not isinstance(body, bytes): body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", ct + "; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_HEAD(self):
        ok = urllib.parse.urlparse(self.path).path.rstrip("/").endswith("/fiapi")
        self.send_response(200 if ok else 405); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path; p = p[p.index("/fiapi") + 6:] if "/fiapi" in p else p
        if p in ("", "/"): return self.send(200, PAGE, "text/html")
        m = re.fullmatch(r"/v1/(company|validate/(ytunnus|iban|viite|hetu))/([^/]{1,60})", p)
        if not m: return self.send(404, {"error": "not found; see /fiapi/"})
        if not allow(ip_of(self)): return self.send(429, {"error": f"free tier: {FREE_PER_DAY} requests/day per IP"})
        v = urllib.parse.unquote(m[3])
        if m[1] == "company": code, b = lookup(v); return self.send(code, b)
        f = {"ytunnus": ytunnus_ok, "iban": iban_ok, "viite": viite_ok, "hetu": hetu_ok}[m[2]]
        return self.send(200, {"type": m[2], "valid": f(v)})
ThreadingHTTPServer(("127.0.0.1", 8101), H).serve_forever()
