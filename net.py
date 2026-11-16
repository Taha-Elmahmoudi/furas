"""HTTP with a SQLite cache, retries and polite pauses. Failures return None, never crash a run."""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import time
from pathlib import Path

import requests

log = logging.getLogger("furas")


class Net:
    def __init__(self, cache_path: Path, pause: float = 0.3):
        self.db = sqlite3.connect(str(cache_path))
        self.db.execute("CREATE TABLE IF NOT EXISTS http (k TEXT PRIMARY KEY, v TEXT, t REAL)")
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "Furas/1.0 (personal job search)"
        self.pause = pause

    def get_json(self, url: str, params: dict | None = None, auth: tuple | None = None, ttl_hours: float = 12):
        """GET a JSON document. Cached for ttl_hours; None if it cannot be fetched."""
        return self._fetch("GET", url, params=params, auth=auth, ttl_hours=ttl_hours, as_json=True)

    def post_json(self, url: str, body: dict, ttl_hours: float = 12):
        """POST a JSON body, JSON back (Workday's job search works this way). Cached like get_json."""
        return self._fetch("POST", url, body=body, ttl_hours=ttl_hours, as_json=True)

    def get_text(self, url: str, params: dict | None = None, ttl_hours: float = 12) -> str | None:
        """GET a text document such as XML or RSS. Cached like get_json."""
        return self._fetch("GET", url, params=params, ttl_hours=ttl_hours, as_json=False)

    @staticmethod
    def _key(method: str, url: str, params, body, as_json: bool) -> str:
        return hashlib.sha256(json.dumps([method, url, params, body] if method == "POST" or not as_json
                                         else [url, params], sort_keys=True).encode()).hexdigest()

    def has(self, url: str, params: dict | None = None, ttl_hours: float = 12) -> bool:
        """True when get_json(url, params) would be answered from the cache (no request sent)."""
        row = self.db.execute("SELECT t FROM http WHERE k=?", (self._key("GET", url, params, None, True),)).fetchone()
        return bool(row) and time.time() - row[0] < ttl_hours * 3600

    def _fetch(self, method: str, url: str, params=None, auth=None, body=None, ttl_hours: float = 12,
               as_json: bool = True):
        k = self._key(method, url, params, body, as_json)
        row = self.db.execute("SELECT v, t FROM http WHERE k=?", (k,)).fetchone()
        if row and time.time() - row[1] < ttl_hours * 3600:
            return json.loads(row[0])
        delay = 2.0
        for attempt in range(4):
            try:
                r = self.s.request(method, url, params=params, auth=auth, json=body, timeout=30)
            except requests.RequestException as e:
                log.debug("network error %s: %s", url, e)
                r = None
            if r is not None and r.status_code == 200:
                if as_json:
                    try:
                        out = r.json()
                    except ValueError:
                        return None
                else:
                    out = r.text
                self.db.execute("INSERT OR REPLACE INTO http VALUES (?,?,?)", (k, json.dumps(out), time.time()))
                self.db.commit()
                time.sleep(self.pause)
                return out
            if r is not None and r.status_code not in (429, 500, 502, 503, 504):
                log.debug("HTTP %s on %s", r.status_code, url)
                return None
            time.sleep(delay)
            delay *= 2
        return None
