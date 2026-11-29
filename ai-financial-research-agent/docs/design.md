# Architecture decisions and limits

## Snapshot as the replay boundary

Schema v1 records company, provenance, primary HTML, accession, form, report end, filing date, acceptance timestamp and SEC Company Facts. Syncs record their retrieval time. Network inputs are cached in SQLite with URL, fetch time, content digest and response bytes. Mutable endpoints expire after one hour. Archive documents are cached by their accession URL. A validated snapshot replaces its destination atomically. Publication time governs eligibility, while retrieval time describes collection.

Packaged Meridian inputs are authored synthetic data with fixed identifiers, amounts and timestamps. Its June amendment, March event, May quarter and embedded filing instruction exercise adverse conditions. Apple inputs are a hand-curated reconstruction pointing to the original public disclosure. Its prose is paraphrased. Its amounts were converted from reported millions of US dollars. The bundled material contains no redistributed raw filing, private account data or market feed. The SEC acceptance time for Apple was 06:01:36 US Eastern on November 1, 2024, equivalent to 10:01:36 UTC. [Apple filing detail](https://www.sec.gov/Archives/edgar/data/320193/000032019324000123/0000320193-24-000123-index.htm)

## Small in-memory index

The default corpus fits in memory. Lexical ranking plus explicit synonym groups keep retrieval inspectable and reproducible without a database server or embedding model. The SQLite database holds ingestion responses. Rankings use deterministic tie breaks. The parser splits visible HTML blocks into chunks of up to 140 whitespace-delimited words, bounded by item headings. Each passage carries a section, accession, source link and SHA-256 digest. Text-fragment links are a fallback for headings without HTML anchors. Some browsers open such links at the top of the document.

## Source-controlled claims

Each JSON brief has a version, company, cutoff, unit, provenance, sections, unknowns and an evidence map. Fact evidence identifies its accession, taxonomy concept, unit, exact period and decimal value. Passage evidence contains the cited text and hash. Basic instruction-pattern filtering and HTML cleanup reduce noise. The trust boundary is the restricted output contract. A model can choose an admissible passage ID for the specified section or return null. The application recomputes numerical comparisons and validates the exported text, dates, citations and evidence against the selected snapshot. Even a valid passage can be poorly chosen. Validation establishes correspondence to the source, not independent verification of an issuer’s statement.

## Coverage

- The as-of cutoff applies to the loaded corpus. A limited live snapshot can omit older annual reports. A cutoff after the last captured filing cannot establish continued coverage.
- SEC sync uses recent submissions only. Historical submission shards, exhibits, custom taxonomies, segment dimensions, OCR, foreign issuer forms and currency conversion are outside this slice. HTML and XBRL processing use primary HTML and SEC’s normalized Company Facts JSON. Direct XBRL instance parsing is outside this slice.
- Filings with unusual item layouts may yield unclassified chunks or absent sections. General search returns candidate passages. Report generation supports business, risks and annual revenue trends. An amendment containing only selected sections can leave older evidence relevant.
- The annual lookup recognizes three US-GAAP revenue concepts, in a fixed order. It abstains when no same-concept pair exists. Instant and quarterly facts remain available through exact lookup. Percentage changes use a positive prior-year denominator and round to two decimal places.
- The deterministic path uses no random sampling, external inference or credentials. Optional model selection depends on the installed model. The report retains the selected evidence IDs so validation works without rerunning inference.
