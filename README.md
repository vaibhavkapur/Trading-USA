# AI Financial Research Agent

A point-in-time filing research tool. The SEC adapter resolves tickers and CIKs, identifies itself with a contact email, and caches read-only responses in SQLite. Run one sync at a time. Each client spaces requests by at least 250 ms and respects bounded retries.

From this directory, create a Python 3.9+ virtual environment and install the pinned dependencies in `requirements.lock`. Run `python -m pytest` for the offline checks.

The parser accepts 10-K, 10-Q, 8-K and their amendments. It reads consolidated XBRL Company Facts by accession, preserves decimal values and period boundaries, and rejects conflicting observations. Packaged snapshots include a synthetic issuer and a small, labeled Apple filing reconstruction.

Each query builds an index restricted to filings accepted by its cutoff. Passage ranking combines BM25 and a small financial synonym vocabulary. Annual comparisons require contiguous fiscal years, one concept and one unit. Amendments take effect at acceptance.

The deterministic writer selects a cited passage for business and risk, computes the revenue comparison with Decimal, and records missing evidence under Unknowns. The optional Ollama selector can choose only a retrieved passage ID or abstain. All exports pass the same citation and arithmetic validator.
