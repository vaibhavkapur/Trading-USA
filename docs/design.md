# Design decisions

## Use a local filing index and deterministic extraction

A manifest serves as the offline filing poller. Version 1 stores acceptance time independently of period end. Before parsing, the index validates unique accessions and unambiguous acceptance order. A replacement must refer to an earlier version of the same form and fiscal quarter. Each report is materialized before the replay advances. A cutoff is inclusive and future source documents are never parsed.

The SEC publishes submissions and standardized XBRL facts. Real-world integration would need to preserve accession-level acceptance times and handle issuer-specific tags, calendars and filing structures. The MVP uses synthetic disclosures so the full corpus and gold labels can travel with the project. SEC resources describe the live interfaces and fair-access guidance. [EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) · [Developer resources](https://www.sec.gov/about/developer-resources)

The fixture dialect is well-formed XHTML without a namespace. Each financial table has a visible caption containing duration, period end, USD scale and share index. Each body row has a unique evidence ID, metric label, accounting basis and signed number. Parentheses denote negative numbers. An em dash or N/A denotes a missing value. Basis or unit ambiguity rejects the filing. Supported management outlook paragraphs specify basis, revenue, a fiscal target, low and high bounds, and scale. Unsupported prose contributes no claims. Absence of a recognized range produces an unavailable-guidance alert.

## Align periods before calculating changes

Fiscal keys derive from the statement end date and the manifest's fiscal year-end month. A direct quarterly observation has priority. First-quarter YTD equals the quarter. For later quarters, subtract consecutive same-year cumulative revenue or operating income, retaining both citations. If the prior cumulative statement was revised after the current statement, the residual would mix vintages, so the derived quarter is unavailable. Weighted-average diluted EPS cannot be derived by subtracting cumulative EPS.

Compare the same metric and GAAP basis across one or four fiscal quarters. Convert earlier EPS to the later share basis using prior EPS times prior index divided by current index. A two-for-one split doubles the index. Compute absolute changes even across a loss or zero baseline. Publish percentage growth only for positive baselines. Operating margin divides GAAP operating income by positive GAAP revenue. Prior margin and the percentage-point change are available when their inputs exist.

The QoQ bridge assigns the change in revenue directly. The contribution from implied costs equals the operating income change less the revenue change. Guidance comparisons require the same target, metric and basis in the preceding quarter's snapshot, or in the parent filing for an amendment. Comparing both range endpoints distinguishes a raise, cut, maintained range and reshaped range.

## Publish one evidence-bearing report per event

Version 1 JSON is the shared input to presentation and downstream consumers. Dates are ISO UTC and money uses decimal strings. Reports carry the release, raw observations, comparisons, operating bridge, guidance, consensus status, evidence-bearing narrative and alerts. Each citation includes the accession, publication timestamp, file, anchor, context and excerpt. An amendment used as an input is identified in the report.

The short fixture history fits in memory. A static dashboard and a standard-library zipapp keep replay reproducible without a server, database or model dependency. The synthetic benchmark measures behavior only within the supported disclosure dialect.
