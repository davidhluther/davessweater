#!/usr/bin/env python3
"""
indexnow_ping.py — tell IndexNow (Bing, Yandex, and the engines that read
their index) that URLs on davessweater.com changed.

Usage: python3 scripts/indexnow_ping.py /reports/some-page [/another ...]

The key below is public by design: IndexNow proves ownership by fetching
https://davessweater.com/<key>.txt, which lives in public/. Stdlib only.
Run it after the deploy is live; the engines fetch the key file first.
"""
import json
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HOST = "davessweater.com"
KEY = "306bc1d5097145a087ba1e575bc66fd1"


def main() -> int:
    paths = sys.argv[1:]
    if not paths:
        print(__doc__)
        return 2
    urls = [f"https://{HOST}{p if p.startswith('/') else '/' + p}" for p in paths]
    body = json.dumps({
        "host": HOST, "key": KEY, "keyLocation": f"https://{HOST}/{KEY}.txt", "urlList": urls,
    }).encode()
    req = Request("https://api.indexnow.org/indexnow", data=body,
                  headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urlopen(req, timeout=30) as resp:
            print(f"IndexNow accepted {len(urls)} URL(s): HTTP {resp.status}")
            return 0
    except HTTPError as e:
        print(f"IndexNow refused: HTTP {e.code} {e.reason}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
