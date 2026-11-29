import json
import os
import tempfile
from dataclasses import asdict
from datetime import timezone, datetime
from pathlib import Path

from .corpus import parse_snapshot
from .domain import ResearchError, utc
from .edgar import FORMS, TICKERS, archive_url, resolve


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
        company = resolve(identifier, json.loads(client.get(TICKERS)))
        sub = json.loads(
            client.get(f"https://data.sec.gov/submissions/CIK{company.cik}.json")
        )
        if str(sub["cik"]).zfill(10) != company.cik:
            raise ResearchError("SEC submissions CIK mismatch")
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
        facts = json.loads(
            client.get(
                f"https://data.sec.gov/api/xbrl/companyfacts/CIK{company.cik}.json"
            ),
            parse_float=str,
        )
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
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            company=asdict(company),
            filings=rows,
            companyfacts=facts,
        )
        parse_snapshot(raw)
        return raw
    except ResearchError:
        raise
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise ResearchError(f"Invalid SEC response: {exc}") from exc
