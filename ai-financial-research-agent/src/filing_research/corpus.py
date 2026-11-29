"""Parse versioned local snapshots, preserving accession-level publication times."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import quote

from bs4 import BeautifulSoup

from .domain import Chunk, Company, Filing, FinancialFact, ResearchError, cik, utc
from .edgar import FORMS, archive_url

DATA = Path(__file__).with_name("data")
ITEM = re.compile(r"^item\s+(\d+(?:\.\d+|[a-z])?)(?:\s*[.:–—-]\s*|\s+|$)", re.I)
BLOCKS = ["h1", "h2", "h3", "h4", "p", "div", "li", "td"]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def passages(filing, html):
    soup = BeautifulSoup(html, "html.parser")
    for node in soup.select(
        "script,style,template,noscript,nav,[hidden],ix\\:hidden,ix\\:header"
    ):
        node.decompose()
    for node in soup.find_all(style=True):
        if node.attrs and re.search(
            r"display\s*:\s*none|visibility\s*:\s*hidden", node["style"], re.I
        ):
            node.decompose()
    section, anchor = "Unclassified", ""
    seen = set()
    for node in soup.find_all(BLOCKS):
        if node.find(BLOCKS):
            continue
        text = " ".join(node.stripped_strings)
        text = " ".join(text.split())
        link = node.find("a", href=True)
        if not text or (
            link and node.get_text(strip=True) == link.get_text(strip=True)
        ):
            continue
        if ITEM.match(text) and len(text) <= 180:
            section = text
            anchor = quote(str(node.get("id") or ""), safe="")
            continue
        # Some filers put the item number and heading in adjacent cells.
        if ITEM.fullmatch(section) and len(text) <= 110 and not text.endswith("."):
            section += " " + text
            continue
        if len(text) < 20:
            continue
        # Keep chunks within their original section, even for oversized paragraphs.
        words = text.split()
        for offset in range(0, len(words), 140):
            passage = " ".join(words[offset : offset + 140])
            sha = digest(passage)
            identity = f"{filing.accession}:p:{digest(section + '|' + passage)[:20]}"
            if identity in seen:
                continue
            seen.add(identity)
            fragment = anchor or ":~:text=" + quote(
                section if section != "Unclassified" else passage[:60], safe=""
            )
            yield Chunk(
                identity,
                filing,
                section,
                passage,
                sha,
                filing.source_url + "#" + fragment,
            )


def parse_facts(raw, filings):
    unique = {}
    for taxonomy, concepts in raw["facts"].items():
        for tag, concept in concepts.items():
            for unit, rows in concept["units"].items():
                for row in rows:
                    filing = filings.get(row["accn"])
                    if filing is None:
                        continue
                    filed_at = date.fromisoformat(row["filed"])
                    if row["form"] != filing.form or filed_at != filing.filed:
                        raise ResearchError("XBRL fact disagrees with filing metadata")
                    start = date.fromisoformat(row["start"]) if "start" in row else None
                    end = date.fromisoformat(row["end"])
                    value = Decimal(str(row["val"]))
                    if (start and start > end) or not value.is_finite() or not unit:
                        raise ResearchError("Invalid XBRL period, unit, or value")
                    name = taxonomy + ":" + tag
                    identity = f"{filing.accession}:f:{digest(f'{name}|{unit}|{start}|{end}')[:20]}"
                    fact = FinancialFact(
                        identity, filing, name, unit, start, end, value, filed_at
                    )
                    if identity in unique and unique[identity] != fact:
                        raise ResearchError(
                            "Conflicting XBRL values for the same evidence"
                        )
                    unique[identity] = fact
    return tuple(unique.values())


@dataclass(frozen=True)
class Corpus:
    company: Company
    provenance: str
    filings: tuple[Filing, ...]
    chunks: tuple[Chunk, ...]
    facts: tuple[FinancialFact, ...]


def parse_snapshot(raw) -> Corpus:
    try:
        if type(raw["schema_version"]) is not int or raw["schema_version"] != 1:
            raise ResearchError("Unsupported snapshot schema version")
        company = Company(**raw["company"])
        if (
            not isinstance(raw["provenance"], str)
            or not isinstance(company.name, str)
            or not company.name.strip()
            or not isinstance(company.ticker, str)
        ):
            raise ResearchError("Invalid snapshot provenance or company metadata")
        if (
            cik(company.cik) != company.cik
            or cik(raw["companyfacts"]["cik"]) != company.cik
        ):
            raise ResearchError("Snapshot CIK mismatch")
        filings, chunks = {}, []
        for row in raw["filings"]:
            url = archive_url(company.cik, row["accession"], row["document"])
            if raw["provenance"] == "synthetic":
                url = "fixture:///" + row["document"]
            filing = Filing(
                row["accession"],
                row["form"],
                utc(row["accepted_at"]),
                date.fromisoformat(row["filed"]),
                date.fromisoformat(row["period"]),
                url,
            )
            if filing.form not in FORMS or filing.accession in filings:
                raise ResearchError("Invalid form or duplicate accession")
            filings[filing.accession] = filing
            chunks.extend(passages(filing, row["html"]))
        return Corpus(
            company,
            raw["provenance"],
            tuple(filings.values()),
            tuple(chunks),
            parse_facts(raw["companyfacts"], filings),
        )
    except ResearchError:
        raise
    except (KeyError, ValueError, TypeError, AttributeError, InvalidOperation) as exc:
        raise ResearchError(f"Malformed snapshot: {exc}") from exc


def load_snapshot(path) -> Corpus:
    try:
        return parse_snapshot(json.loads(Path(path).read_bytes(), parse_float=Decimal))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise ResearchError(f"Cannot read snapshot: {exc}") from exc
