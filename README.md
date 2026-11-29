# Quantitative Backtesting Platform

A local research harness for synthetic US equity sessions. Python 3.9+ with system IANA time zone data can run the fixture checks without installing dependencies.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests
```

The finite exchange calendar covers November 18 through December 13, 2024, including Thanksgiving and the Friday early close. All prices are raw USD. The optional LEAN adapter targets the immutable official build in `config/lean.lock.json`.
