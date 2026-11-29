# Architecture decisions

## Use one transactional SQLite store

The account snapshot, marked positions, kill switches, active policy and open reservations occupy a versioned ledger row. Indexed audit records preserve the inputs and outcomes. Every writer obtains an immediate transaction before reading the ledger, checking order uniqueness and counting recent attempts. The database commit is the approval boundary. SQLite supplies the same boundary for independent processes opening the same local database. An in-process mutex also permits threads to share one connection.

The embedded database makes the offline demonstration reproducible and keeps deployment to a single executable. This implementation trades writer concurrency and ledger rewrite cost for a small auditable transaction. A multi-host PostgreSQL design would need separate contention, isolation and recovery measurements.

## Reserve for independent fills

For a symbol with signed marked position P, the possible exposure is bounded by P minus all sell reservations and P plus all buy reservations. Independent fills can realize different endpoints across symbols. The worst gross projection adds their largest magnitudes. The worst net projection compares the all-low and all-high sums. The bounds include the possibility of no fills, so even a risk-reducing order can be rejected when the starting book already breaches policy. Accumulation uses checked 128-bit arithmetic. A failed projection cannot approve an order.

## Keep replay and observation separate

A versioned scenario drives explicit UTC timestamps and simulated principals into the same domain operations exercised by the concurrent tests. Only a fresh ledger can be initialized by replay. The ordered audit captures the actual evaluated revisions and results. The read-only HTTP process has no command endpoints. A single order may explain several reason-counter increments. The order-outcome counter counts the order once.
