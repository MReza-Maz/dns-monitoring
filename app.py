#!/usr/bin/env python3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import configparser, json, re, subprocess, time

ROOT=Path(__file__).resolve().parent
C=configparser.ConfigParser(); C.read(ROOT/"config.ini")
HOST=C.get("web","listen",fallback="0.0.0.0")
PORT=C.getint("web","port",fallback=80)
LOG=Path(C.get("bind","query_log",fallback="/var/log/named/queries.log"))
STATS=Path(C.get("bind","stats_file",fallback="/var/cache/bind/named.stats"))
MAX=C.getint("bind","max_log_bytes",fallback=20971520)
WINDOW=C.getint("bind","client_window_minutes",fallback=60)
RATE_WINDOW=C.getint("bind","query_window_seconds",fallback=60)

def run(args):
    try:
        p=subprocess.run(args,text=True,capture_output=True,timeout=5)
        return (p.stdout.strip() if p.returncode==0 else None), (None if p.returncode==0 else (p.stderr or p.stdout).strip())
    except Exception as e: return None,str(e)

def parse_log():
    clients=Counter(); types=Counter(); recent=[]; total=0; last=None
    if not LOG.exists(): return clients,types,total,recent,last,f"Query log not found: {LOG}"
    try:
        if LOG.stat().st_size>MAX: return clients,types,total,recent,last,f"Log exceeds {MAX} bytes; rotate it or increase max_log_bytes."
        cutoff=time.time()-WINDOW*60
        with LOG.open(encoding="utf-8",errors="replace") as f:
            for line in f:
                m=re.search(r'(?P<date>\d{1,2}-[A-Za-z]{3}-\d{4}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+client\s+@\S+\s+(?P<ip>[^#\s]+)#\d+.*?:\s+query:\s+\S+\s+\S+\s+(?P<type>\S+)',line)
                m=re.search(r'(?P<date>\d{2}-[A-Za-z]{3}-\d{4}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+.*?\bclient\s+@\S+\s+(?P<ip>[^#\s]+)#\d+.*?\bquery:\s+\S+\s+IN\s+(?P<type>\S+)',line)
                if not m: continue
                total+=1; types[m.group("type").upper()]+=1; last=m.group("date")
                try: ts=datetime.strptime(m.group("date").split(".")[0],"%d-%b-%Y %H:%M:%S").timestamp()
                except ValueError: continue
                if ts>=cutoff:
                    clients[m.group("ip").strip("[]")]+=1; recent.append(ts)
        return clients,types,total,recent,last,None
    except Exception as e: return clients,types,total,recent,last,str(e)

def read_stats():
    data = {}
    if not STATS.exists():
        return data, f"Statistics file not found: {STATS}"
    section = "default"
    try:
        for line in STATS.read_text(errors="replace").splitlines():
            if line.startswith("++") and line.endswith("++"):
                section = line.strip("+ ").strip() or "default"
                data.setdefault(section, {})
                continue
            m = re.match(r"^\s*(\d+)\s+(.+?)\s*$", line)
            if m:
                value = int(m.group(1))
                key = m.group(2).strip()
                data.setdefault(section, {})[key] = value
        return data, None
    except Exception as e:
        return data, str(e)

def find_stat(data, terms, section=None):
    sections = [section] if section else data.keys()
    for sec in sections:
        for key, value in data.get(sec, {}).items():
            if all(t.lower() in key.lower() for t in terms):
                return value
    return None

def port(proto):
    out,err=run(["ss","-H","-ln",proto])
    return "unknown" if out is None else ("listening" if re.search(r":53(?:\s|$)",out) else "not listening")

def snapshot():
    state,serr=run(["systemctl","is-active","named"])
    if state is None: state,serr=run(["systemctl","is-active","bind9"])
    clients,types,total,recent,last,lerr=parse_log()
    stats,sterr=read_stats(); now=time.time()
    qps=sum(1 for t in recent if now-t<=RATE_WINDOW)/max(1,RATE_WINDOW)
    return {"timestamp":int(now),"service":{"state":state or "unknown","active":state=="active"},
      "ports":{"udp53":port("-u"),"tcp53":port("-t")},
      "queries":{"logged_total":total,"rate_per_second":round(qps,2),"unique_clients":len(clients),
        "client_window_minutes":WINDOW,"last_query":last,
        "types":[{"type":k,"count":v} for k,v in types.most_common()],
        "clients":[{"ip":k,"queries":v} for k,v in clients.most_common(100)]},
      "statistics": {
          "recursive_clients": find_stat(stats, ["recursive", "clients"]),
          "success_responses": find_stat(stats, ["responses", "success"]),
          "nxrrset": find_stat(stats, ["nxrrset"]),
          "nxdomain": find_stat(stats, ["nxdomain"]),
          "servfail": find_stat(stats, ["servfail"]),
          "cache_hits": find_stat(stats, ["cache", "hits"], "Cache Statistics"),
          "cache_misses": find_stat(stats, ["cache", "misses"], "Cache Statistics")
      },
      "errors":{"service":serr,"query_log":lerr,"stats":sterr}}

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        path=self.path.split("?",1)[0]
        if path=="/api/status":
            body=json.dumps(snapshot()).encode()
            self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Cache-Control","no-store"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        names={"/":"index.html","/index.html":"index.html","/style.css":"style.css","/app.js":"app.js"}
        if path not in names: self.send_error(404); return
        body=(ROOT/"web"/names[path]).read_bytes()
        typ="text/html" if path in ("/","/index.html") else ("text/css" if path=="/style.css" else "application/javascript")
        self.send_response(200); self.send_header("Content-Type",typ+"; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self,fmt,*args): print("%s - %s"%(self.address_string(),fmt%args),flush=True)

print(f"DNS Monitor listening on {HOST}:{PORT}",flush=True)
ThreadingHTTPServer((HOST,PORT),H).serve_forever()
