# Options Strategy Engine

Price a synthetic European call debit vertical and inspect the exposure left by a partially filled short leg. The demo uses the Python standard library and writes its scenario results as JSON.

## Run the demo

From this directory, run the default partial-fill fixture and then fill both legs.

```sh
python3 spreads.py
python3 spreads.py --contracts 2 --short-fills 2
```

The default fixture fills two long calls and one short call. The remaining long call leaves the upside uncapped. The net debit and maximum loss are both $445.00. At a $105.00 expiration price, the simulated position earns $555.00 after the entry debit.

## Verification

```sh
python3 -m unittest -v
```

The test checks expiration payoffs and leg constraints.

## Scope and assumptions

The engine accepts long-first fills and applies a 100-share contract multiplier. It reports per-share Black–Scholes Greeks at zero interest and expiration payoffs in integer cents. Early exercise, assignment, fees and live chains are outside the model. [Implementation plan](plan.md)
