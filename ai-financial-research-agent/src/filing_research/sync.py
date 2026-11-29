import json
import os
import tempfile
from dataclasses import asdict
from datetime import timezone, datetime
from pathlib import Path

from .corpus import parse_snapshot
from .domain import Company, ResearchError, cik, utc
from .edgar import FORMS, TICKERS, SecHttpError, archive_url, resolve


def atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = tmp.name
        try:
            tmp.write(text.encode())
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            os.unlink(name)
            raise
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def snapshot(client, identifier, as_of, limit):
    if not 1 <= limit <= 50:
        raise ResearchError("Choose a filing limit from 1 through 50")
    try:
        if identifier.strip().isdigit():
            number = cik(identifier.strip())
            company = None
        else:
            company = resolve(identifier, json.loads(client.get(TICKERS)))
            number = company.cik
        sub = json.loads(
            client.get(f"https://data.sec.gov/submissions/CIK{number}.json")
        )
        if cik(sub["cik"]) != number:
            raise ResearchError("SEC submissions CIK mismatch")
        if company is None:
            tickers = sub.get("tickers") or []
            company = Company(number, tickers[0] if tickers else "", sub["name"])
        recent = sub["filings"]["recent"]
        rows = []
        for i, form in enumerate(recent["form"]):
            if form in FORMS and utc(recent["acceptanceDateTime"][i]) <= as_of:
                rows.append(
                    dict(
                        form=form,
                        accession=recent["accessionNumber"][i],
                        accepted_at=recent["acceptanceDateTime"][i],
                        filed=recent["filingDate"][i],
                        period=recent["reportDate"][i],
                        document=recent["primaryDocument"][i],
                    )
                )
        rows.sort(
            key=lambda row: (utc(row["accepted_at"]), row["accession"]), reverse=True
        )
        rows = rows[:limit]
        if not rows:
            raise ResearchError(
                "No eligible filings in the SEC recent submissions window"
            )
        for row in rows:
            url = archive_url(company.cik, row["accession"], row["document"])
            row["html"] = client.get(url).decode("utf-8")
        # Retain fractional JSON numbers as decimal strings during snapshot serialization.
        try:
            facts = json.loads(
                client.get(
                    f"https://data.sec.gov/api/xbrl/companyfacts/CIK{company.cik}.json"
                ),
                parse_float=str,
            )
        except SecHttpError as exc:
            if exc.status != 404:
                raise
            facts = {"cik": company.cik, "facts": {}}
        selected = {row["accession"] for row in rows}
        for concepts in facts["facts"].values():
            for concept in concepts.values():
                concept["units"] = {
                    unit: [r for r in records if r["accn"] in selected]
                    for unit, records in concept["units"].items()
                }
        raw = dict(
            schema_version=1,
            provenance="SEC EDGAR",
            selection={
                "as_of": as_of.isoformat(),
                "limit": limit,
                "scope": "recent submissions",
            },
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            company=asdict(company),
            filings=rows,
            companyfacts=facts,
        )
        parse_snapshot(raw)
        return raw
    except ResearchError:
        raise
    except (KeyError, IndexError, AttributeError, ValueError, TypeError) as exc:
        raise ResearchError(f"Invalid SEC response: {exc}") from exc
