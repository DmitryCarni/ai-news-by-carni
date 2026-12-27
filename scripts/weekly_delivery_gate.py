"""Fail-closed Weekly continuity gate. No network writes; used only by Weekly publisher."""
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys

def paths(w):
    return [f"weekly/{w}.md",f"en/weekly/{w}.md",
            f"_telegram/weekly/{w}.txt",f"_telegram/en/weekly/{w}.txt"]

def day(w):
    if not re.fullmatch(r"20\d{2}-W\d{2}",w):raise ValueError("invalid-week")
    return dt.date.fromisocalendar(int(w[:4]),int(w[-2:]),4)

def next_week(w):
    y,n,_=(day(w)+dt.timedelta(days=7)).isocalendar()
    return f"{y}-W{n:02d}"

def digest(b):return hashlib.sha256(b).hexdigest()

def verify_receipt(receipt,source,content,edition):
    return (isinstance(receipt,dict) and receipt.get("source_file")==source
            and receipt.get("edition")==edition
            and type(receipt.get("message_id")) is int and receipt["message_id"]>0
            and receipt.get("content_sha256")==digest(content))

def check(w,current,read_main,read_staged,read_receipt):
    expected=paths(w);present=[p for p in expected if p in current]
    if present:
        if len(present)!=4 or any(read_main(p)!=read_staged(p) for p in expected):
            raise ValueError("existing-week-partial-or-conflicting")
        return "already-exact"
    weeks=sorted({m[1] for p in current if (m:=re.fullmatch(r"(?:en/)?weekly/(20\d{2}-W\d{2})\.md",p))},key=day)
    if not weeks:raise ValueError("previous-week-missing")
    prev=weeks[-1]
    if next_week(prev)!=w or not all(p in current for p in paths(prev)):raise ValueError("previous-week-partial-or-non-contiguous")
    for source,edition in zip(paths(prev)[2:],("RU","EN")):
        if not verify_receipt(read_receipt(source),source,read_main(source),edition):
            raise ValueError("previous-week-delivery-unverified:"+source)
    if day(w)>=dt.datetime.now(dt.timezone(dt.timedelta(hours=5))).date():raise ValueError("week-not-closed")
    return "new-exact-sequential"

def git(*args):return subprocess.check_output(["git",*args])
def main(w,staged):
    if not re.fullmatch(r"[0-9a-f]{40}",staged):raise ValueError("invalid-staging-sha")
    current=set(git("ls-tree","-r","--name-only","origin/main").decode().splitlines())
    def read_main(p):return git("show","origin/main:"+p)
    def read_staged(p):return git("show",staged+":"+p)
    def receipt(p):return json.loads(git("show","FETCH_HEAD:_telegram/.state/"+p.removeprefix("_telegram/").removesuffix(".txt")+".json"))
    print("WEEKLY DELIVERY GATE:",w,check(w,current,read_main,read_staged,receipt))
if __name__=="__main__": main(*sys.argv[1:])
