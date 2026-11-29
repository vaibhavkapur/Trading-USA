"""Read-only EDGAR transport. A single serial sync process owns the request budget."""

import hashlib
import json
import logging
import re
import sqlite3
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .domain import Company, ResearchError, cik

LOG = logging.getLogger(__name__)
TICKERS = "https://www.sec.gov/files/company_tickers.json"
FORMS = {"10-K", "10-Q", "8-K", "10-K/A", "10-Q/A", "8-K/A"}


def resolve(identifier, records):
    key = identifier.strip().upper()
    numeric = cik(key) if key.isdigit() else None
    for row in records.values():
        number = cik(row["cik_str"])
        if number == numeric or row["ticker"].upper() == key:
            return Company(number, row["ticker"], row["title"])
    raise ResearchError(f"Unknown ticker or CIK: {identifier}")


def archive_url(number, accession, document):
    if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
        raise ResearchError("Invalid accession number")
    if not re.fullmatch(r"[\w-][\w.\-]*\.html?", document, re.I | re.ASCII):
        raise ResearchError("Unsupported primary filing document")
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik(number))}/{accession.replace('-', '')}/{document}"


class SecHttpError(ResearchError):
    def __init__(self, status, url):
        super().__init__(f"SEC HTTP {status} at {url}")
        self.status = status


class Edgar:
    def __init__(
        self,
        cache: Path,
        contact: str,
        *,
        transport=None,
        sleep=time.sleep,
        clock=time.monotonic,
    ):
        if (
            not re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+", contact)
            or not contact.isascii()
            or not contact.isprintable()
        ):
            raise ResearchError(
                "Set SEC_USER_AGENT to your organization and contact email"
            )
        cache.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(cache)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS responses_v1 (url TEXT PRIMARY KEY, fetched REAL, sha TEXT, body BLOB)"
        )
        self.http = httpx.Client(
            headers={"User-Agent": contact},
            timeout=30,
            transport=transport,
            follow_redirects=False,
        )
        self.sleep, self.clock = sleep, clock
        self.last = float("-inf")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.http.close()
        self.db.close()

    def get(self, url):
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in {
            "data.sec.gov",
            "www.sec.gov",
        }:
            raise ResearchError("Unexpected SEC origin")
        cached = self.db.execute(
            "SELECT fetched, sha, body FROM responses_v1 WHERE url=?", (url,)
        ).fetchone()
        if cached and ("/Archives/" in parts.path or time.time() - cached[0] < 3600):
            if hashlib.sha256(cached[2]).hexdigest() != cached[1]:
                raise ResearchError("Cache digest mismatch; rebuild the cache")
            return cached[2]
        for attempt in range(3):
            self.sleep(max(0, self.last + 0.25 - self.clock()))
            self.last = self.clock()
            delay = 2**attempt
            try:
                with self.http.stream("GET", url) as response:
                    status = response.status_code
                    LOG.info(
                        json.dumps(
                            {
                                "event": "sec_get",
                                "url": url,
                                "attempt": attempt + 1,
                                "status": status,
                            }
                        )
                    )
                    if status == 200:
                        body = bytearray()
                        for part in response.iter_bytes():
                            body.extend(part)
                            if len(body) > 64 * 1024 * 1024:
                                raise ResearchError("SEC response exceeds size limit")
                        with self.db:
                            self.db.execute(
                                "INSERT OR REPLACE INTO responses_v1 VALUES (?, ?, ?, ?)",
                                (
                                    url,
                                    time.time(),
                                    hashlib.sha256(body).hexdigest(),
                                    body,
                                ),
                            )
                        return bytes(body)
                    if status not in {429, 500, 502, 503, 504}:
                        raise SecHttpError(status, url)
                    header = response.headers.get("Retry-After")
                    if header:
                        try:
                            seconds = (
                                int(header)
                                if header.isdigit()
                                else (
                                    parsedate_to_datetime(header)
                                    - datetime.now(timezone.utc)
                                ).total_seconds()
                            )
                        except (TypeError, ValueError, OverflowError) as exc:
                            raise ResearchError(
                                "Invalid SEC Retry-After header"
                            ) from exc
                        delay = max(delay, seconds)
                    if delay > 60:
                        raise ResearchError(
                            f"SEC requested a {delay:g}s pause; retry later"
                        )
            except httpx.TransportError as exc:
                LOG.warning(
                    json.dumps(
                        {"event": "sec_transport_error", "error": type(exc).__name__}
                    )
                )
            if attempt < 2:
                self.sleep(delay)
        raise ResearchError(f"SEC retries exhausted at {url}")
