# AI Financial Research Agent

A point-in-time filing research tool. The SEC adapter resolves tickers and CIKs, identifies itself with a contact email, and caches read-only responses in SQLite. Run one sync at a time. Each client spaces requests by at least 250 ms and respects bounded retries.

From this directory, create a Python 3.9+ virtual environment and install the pinned dependencies in `requirements.lock`. Run `python -m pytest` for the offline checks.
