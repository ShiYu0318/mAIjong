"""Download Tenhou Phoenix-table logs (mjlog XML) for local research only.

One request at a time, at least `--interval` seconds apart, resumable; stops on 408/429/5xx.
Logs are never redistributed (Tenhou forbids it) and stay under data/ (git-ignored).

    python research/tenhou_fetch.py data/tenhou/ids_4p.txt data/tenhou/logs
"""

from __future__ import annotations

import argparse
import gzip
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (research-client)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    ids = [x.strip() for x in args.ids.read_text().split() if x.strip()]
    todo = [i for i in ids if not (args.out / f"{i}.xml.gz").exists()]
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(ids)} ids, {len(todo)} to fetch", flush=True)
    last = 0.0
    for n, log_id in enumerate(todo, 1):
        wait = args.interval - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
        last = time.monotonic()
        req = urllib.request.Request(f"https://tenhou.net/0/log/?{log_id}",
                                     headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                body = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (408, 429) or e.code >= 500:
                print(f"stop at {log_id}: HTTP {e.code} {e.headers.get('Retry-After', '')}")
                sys.exit(1)
            print(f"skip {log_id}: HTTP {e.code}")
            continue
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"stop at {log_id}: {e}")
            sys.exit(1)
        if b"<mjloggm" not in body:
            print(f"skip {log_id}: no mjlog")
            continue
        (args.out / f"{log_id}.xml.gz").write_bytes(gzip.compress(body))
        if n % 200 == 0:
            print(f"{n}/{len(todo)}", flush=True)
    print("done")


if __name__ == "__main__":
    main()
