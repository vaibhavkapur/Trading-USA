"""Extract from the documented XHTML disclosure dialect using visible text."""

import re
from datetime import date
from decimal import Decimal
from xml.etree import ElementTree as ET

from .domain import (
    Citation,
    Claim,
    DataError,
    Disclosure,
    EarningsEvent,
    GuidanceStatement,
    MetricObservation,
    Quarter,
    number,
)
from .feed import Feed

NAMES = {
    "revenue": "revenue",
    "net sales": "revenue",
    "operating income": "operating_income",
    "operating loss": "operating_income",
    "diluted eps": "diluted_eps",
    "diluted earnings per share": "diluted_eps",
}
SCALES = {"units": 1, "thousands": 1000, "millions": 1000000}
TABLE = re.compile(
    r"(Three months|Fiscal year to date) ended (\d{4}-\d\d-\d\d) \| USD (units|thousands|millions) \| share index (\d+(?:\.\d+)?)"
)
GUIDANCE = re.compile(
    r"We expect (GAAP|non-GAAP) revenue for (FY\d{4}(?: Q[1-4])?) of USD ([\d.,]+) to ([\d.,]+) (thousand|million)\."
)
CLAIM = re.compile(r"Revenue (increased|decreased|was flat) sequentially\.")


def visible(node) -> str:
    return " ".join("".join(node.itertext()).split())


def extract(feed: Feed, event: EarningsEvent) -> Disclosure:
    try:
        doc = ET.parse(feed.root / event.file)
        return _extract(doc, feed, event)
    except (ValueError, OSError, ET.ParseError) as exc:
        raise DataError(f"{event.id}: {exc}") from exc


def _extract(doc, feed, event):
    ids = [n.attrib["id"] for n in doc.iter() if "id" in n.attrib]
    if len(ids) != len(set(ids)):
        raise DataError("duplicate evidence anchor")

    def cite(node, context, quote):
        anchor = node.get("id", "")
        if not re.fullmatch(r"[a-z][a-z0-9-]*", anchor):
            raise DataError("missing or invalid evidence anchor")
        return Citation(event.id, event.file, anchor, context, quote, event.filed_at)

    facts, outlook, claims = [], [], []
    seen = set()
    for table in doc.iter("table"):
        caption = table.findtext("caption", "").strip()
        match = TABLE.fullmatch(caption)
        if not match:
            raise DataError(f"unsupported table context {caption!r}")
        label, end, scale, index = match.groups()
        period = Quarter.ending(date.fromisoformat(end), feed.year_end)
        if period != event.period or Decimal(index) <= 0:
            raise DataError("inconsistent period or share index")
        duration = "quarter" if label == "Three months" else "ytd"
        for row in table.findall("./tbody/tr"):
            cells = [visible(cell) for cell in row]
            if len(cells) != 3:
                raise DataError("expected measure, basis and amount")
            name, basis, raw = cells
            metric = NAMES.get(name.lower())
            if metric is None or basis not in {"GAAP", "non-GAAP"}:
                raise DataError(f"unsupported row: {cells}")
            key = (period, duration, metric, basis)
            if key in seen:
                raise DataError(f"duplicate fact: {key}")
            seen.add(key)
            if raw in {"—", "N/A"}:
                continue
            eps = metric == "diluted_eps"
            value = number(raw) * (1 if eps else SCALES[scale])
            facts.append(
                MetricObservation(
                    metric,
                    value,
                    "USD/share" if eps else "USD",
                    period,
                    basis,
                    duration,
                    Decimal(index),
                    (cite(row, caption, " | ".join(cells)),),
                )
            )
    for paragraph in doc.iter("p"):
        sentence = visible(paragraph)
        guidance = GUIDANCE.fullmatch(sentence)
        claim = CLAIM.fullmatch(sentence)
        if guidance:
            basis, target, lo, hi, scale = guidance.groups()
            low, high = number(lo) * SCALES[scale + "s"], number(hi) * SCALES[scale + "s"]
            if high < low or any(g.target == target and g.basis == basis for g in outlook):
                raise DataError("invalid or duplicate guidance range")
            outlook.append(
                GuidanceStatement(
                    "revenue",
                    target,
                    basis,
                    low,
                    high,
                    cite(paragraph, "Management outlook", sentence),
                )
            )
        elif claim:
            claims.append(Claim(claim[1], cite(paragraph, "Management commentary", sentence)))
    if not facts:
        raise DataError("no supported financial observations")
    return Disclosure(event, tuple(facts), tuple(outlook), tuple(claims))
