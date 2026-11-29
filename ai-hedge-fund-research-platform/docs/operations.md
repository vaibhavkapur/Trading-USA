# Operator recovery guide

Commands below assume the default state directory. Place `--state DIRECTORY` before the command to use another directory. The CLI writes JSON to stdout and errors to stderr with exit status 1. Argument syntax errors exit with status 2.

- **Inspect an interrupted ticket.** Run `python3 desk.py dashboard` and expand its trace, or run `python3 desk.py export TICKET`. A stage commits its payload and trace atomically. The last durable event identifies where processing stopped. A recoverable stage error appends a failure record; a process kill can leave the preceding successful checkpoint as the last event.
- **Retry.** Run `python3 desk.py resume TICKET`. Identical registrations, completed stages and repeated identical decisions are idempotent. A concurrent writer can cause a retry error. Resume after the other writer finishes. A worker timeout leaves no partial ledger.
- **Missing evidence or empty replay.** Inspect the filing acceptance time, last known price, cutoff and complete session dates. For invalid research parameters, create a new ticket with a corrected window inside fixture coverage. The original ticket retains its failed attempt.
- **Integrity or schema mismatch.** Recover the exact checked-out release, worker and fixture bytes used for the export. Compare the export’s head with a separately retained copy and run `verify` on its path. Preserve a damaged journal for diagnosis. Restore from a trusted offline backup. A JSON export is a portable research record; this release has no journal-import command.
- **Gate rejection.** Inspect the failed checks in the dashboard and the measured values and policy in the audit. A rejection is terminal. An amended allocation, fee model or brief requires a new ticket ID.
- **Refresh after a decision.** Run `export TICKET`, then `dashboard`. Each export filename is the journal head at the time of export. The dashboard links to the current head’s export when available.
- **Back up.** With the CLI idle and no writers, copy the entire state directory and retain the release that produced it. Use a new state directory to reproduce an experiment without altering existing review records.
