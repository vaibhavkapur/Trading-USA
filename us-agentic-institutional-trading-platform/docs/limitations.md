# Threat model and operating limits

## Authority

The local OS account owns the software, databases and simulation tokens. API permissions separate researchers, proposers, approvers and operators. A trusted operator can control simulated market inputs, time, risk settings and kill state. A person with filesystem access to all role tokens can assume all four roles. Multi-user identity, MFA, external secret management and production segregation of duties require additional infrastructure.

The agent accepts bounded fixture research requests. Retrieved text stays in the evidence record. It cannot select tools, change policy, expose tokens or generate execution commands. The workflow records tool names, evidence identifiers and outputs. It has no external LLM provider in the flagship. The execution adapter accepts only a local simulation account. Compose enforces runtime network isolation. The native process relies on its fixed worker commands and sanitized environment for the offline boundary.

## Evidence and retention

Datasets are project-authored fixtures or the sibling's explicitly documented source excerpts. No credentials or commercial data are required. Synthetic pairs, financial filings, earnings, options and digital assets use separate source universes. The calendar covers only declared sessions. Floating-point Greeks use a European zero-rate, constant-volatility model. The spread grid marks expiration value and models long-first fills. American exercise and assignment require a separate model.

SHA-256 chaining detects accidental changes and inconsistent projections. The local owner could rewrite both the journal and its hashes. Independent export and external retention would be necessary for stronger integrity. Journals persist across restart until the operator removes the selected data directory. Operational reports omit authorization headers. The credential-pattern check covers common key formats. License inventory describes package metadata and preserves vendor notices.

## Simulation and release scope

The equity desk supports one USD account, ALFA and BRAV, whole shares and marketable limit orders. It uses a synthetic displayed-depth model, deterministic venue fees and three schedule slots. Venue allocation uses the sibling router's native price/fee ranking. The desk does not reproduce exchange queue priority, PFOF economics, real brokerage settlement or a national market. A single pending child per parent bounds recovery complexity. Price and fee corrections are supported. A quantity bust or external corporate action requires a separately modeled ledger adjustment.

The UI uses local static HTML and JavaScript. FastAPI serves the terminal and its API from one origin. SQLite, Python workers and local native subprocesses support a single-machine demonstrator. The current throughput baseline is below the proposed 1,000 parent commands/second. See the measured boundaries before drawing performance conclusions.

Paper brokerage eligibility, credentials, data entitlements and geography have not been verified. The flagship keeps external submission disabled, including in its paper capability profile. The plan's optional external brokerage demonstration remains unperformed. Hosted CI results require running the supplied workflow on the remote repository. Checked-in evidence records local runs only.

The November 30, 2026 Grype scan of the tested Linux arm64 runtime reported zero critical and 94 high-severity package matches. Ten high-severity matches have published fixes and involve dependencies in the isolated research environments. The advisory source classified the remaining 84 high-severity matches as `wont-fix`. Multiple package matches can share an advisory. Runtime reachability requires separate assessment. Rebuilding or changing platforms can change the findings. [Image and scan evidence](image-scan-summary.json)
