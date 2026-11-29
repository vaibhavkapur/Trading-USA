# Quantitative Backtesting Platform

A local research harness for synthetic US equity sessions. Python 3.9+ with system IANA time zone data can run the fixture checks without installing dependencies.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
```

The finite exchange calendar covers November 18 through December 13, 2024, including Thanksgiving and the Friday early close. All prices are raw USD. The optional LEAN adapter targets the immutable official build in `src/quantbt/lean.lock.json`.

The three strategies choose a long or flat target at each evaluated close. A target change executes at the next session's opening minute. The replay charges a flat USD fee per fill and adverse basis-point slippage rounded to cents. Only whole shares trade. Earlier fixture sessions warm indicators while the account stays in cash.

```sh
export PYTHONPATH=src
python3 -m quantbt demo
python3 -m quantbt list
python3 -m quantbt inspect RUN_ID
python3 -m quantbt reproduce RUN_ID
```

Each run publishes input snapshots, a versioned manifest, fills, equity, benchmark, metrics and a Markdown report in `runs/RUN_ID/`. Reproduction executes the archived configuration and checks the artifact hashes.

`python3 -m quantbt walk-forward` ranks three lookbacks on expanding training windows, breaks tied net returns by smallest lookback and evaluates each winner on the following four sessions. The default budget permits nine training runs across three folds. Each test account starts flat and can warm indicators from earlier closes. Training archives physically end at the selection cutoff.
