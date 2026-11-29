# AI Hedge Fund Research Platform

An offline, single-operator research desk for a fixed US equity experiment. Python 3.9+ and SQLite provide the typed contracts and append-only journal. Run the foundation checks with `python3 -m unittest discover -s tests`. Cash and prices use integer US cents and rates use basis points.

The filing agent reads numeric Apple FY2024 10-K facts and the market agent reads project-authored prices. Both expose only evidence available by the UTC research cutoff. Fixture bytes are SHA-256 pinned. The fixed hypothesis uses typed facts. Retrieved prose and the brief are stored as data.

The experiment buys whole shares at the first eligible synthetic open, holds, and sells at the final close. Both fills pay a per-side fee rounded up to cents. A fixed worker runs in a fresh Python process with a clean environment, bounded input, CPU and wall timers. No submitted code is executed.
