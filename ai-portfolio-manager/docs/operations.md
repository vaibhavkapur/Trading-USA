# Design decisions and recovery

## Allocation and ledger

The fixed cash sleeve gives the three strategies a comparable risky allocation. A free cash weight would let minimum variance choose an all-cash portfolio. SciPy HiGHS finds a feasible point for caps, target cash and turnover. SLSQP uses analytic gradients for the constrained objective. A positive covariance ridge handles identical histories. Numerical residual checks run before decimal weight serialization. Actual cash and exposure constraints use the rounded order basket and post-fee NAV.

The package uses NumPy/SciPy and a local SQLite ledger to keep a checkout runnable without infrastructure. SQLite serializes competing writers with an immediate transaction. The approval, fills, balances and trace commit together. SHA-256 identifies canonical version-1 JSON. Decimal fields serialize as strings. File access controls protect the working ledger. The digest supports review integrity within that trust boundary.

Explanations use a finite set of computed facts. The optional local model orders those facts by relevance. Risk gates and order sizing consume only deterministic inputs. The default deterministic explanation and optional model source are labeled in the dashboard.

## Operator recovery

| Observable condition | Action |
| --- | --- |
| Missing, nonpositive or unexpected quote, invalid chronology or unsupported schema | Correct the source file and run the demo again. Every history row and snapshot needs the full policy universe. |
| Infeasible cash, caps or turnover | Review starting holdings and the policy. Use a feasible, versioned configuration for the next proposal. |
| Rounded basket breaches a limit | Inspect lot sizes, fee rate, floor, caps and turnover. A feasible continuous target can still lack a feasible rounded basket. The adapter rejects the batch. |
| No trade required | Inspect the drift and projected exposure. A further proposal at the same marks can produce zero orders. |
| Unknown hash, expired approval or changed policy/portfolio | Run the demo, inspect the fresh dashboard and approve its full hash. |
| Fixture changed on an existing ledger | Keep the original ledger for audit and supply a new path with `--db` for the revised fixture. |
| Local model unavailable or invalid output | Start the named local model and retry, or omit `--model` for the labeled deterministic explanation. |
| CLI interrupted or database busy | Inspect `trace` and retry the exact hash. A committed fill returns its stored receipt. SQLite rolls back interrupted transactions. |
| Lost dashboard | Run the demo again to render a new review. Use the ledger trace to inspect previous fills. |

CLI errors emit a versioned JSON reason on stderr and exit with status 2. Execution refusals appear in the ledger trace. The trace command opens the database read-only and can inspect events even if the original fixture or policy is unavailable.

## Reproducibility

The checked-in fixture is generated data. Seed 15 supplied a shared Gaussian factor and independent per-asset draws across 37 weekdays. The series are scaled to final marks of 100, 50 and 80 USD for EQTY, BOND and REAL. The replay then applies 125, 47 and 78 USD at the next tick. Input hashes cover all fixture contents. A new current-time proposal has a fresh expiry and hash. Regression tests use fixed UTC clocks and compare ledger outcomes across independent replays.
