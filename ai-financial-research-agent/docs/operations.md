# Running and recovering the service

Start with the offline demo and compare its JSON against the golden fixtures. The CLI exits 0 on success and 2 for handled input, validation, cache or provider failures. Errors go to stderr. The API returns HTTP 422 for invalid inputs. A valid report can contain empty sections when evidence is missing. Inspect its unknowns and cutoff.

- **SEC refuses a request.** Check the contact user-agent, network and aggregate request volume. A 403 or redirect stops ingestion. A 429, selected server error or transport failure is retried within the attempt budget. A Retry-After longer than 60 seconds stops the sync. Wait for the advertised interval before manually retrying.
- **Cache digest mismatch or malformed data.** Preserve the original cache for inspection and pass a fresh path with `--cache`. A failed sync leaves an existing output snapshot intact. Review source data for conflicting facts before generating from a replacement.
- **No filings or revenue pair.** Inspect the CIK and the offset-aware timestamp. Increase the sync limit when recent 8-Ks displace a 10-K. A missing prior fiscal year, incompatible unit or concept, or missing section causes abstention. The report does not substitute an estimate.
- **Invalid citation or snapshot version.** Re-run validation with the original snapshot, issuer, cutoff and unit. Regenerate the export after correcting the underlying input. Reports and snapshots are version 1 contracts.
- **Local model error.** Confirm Ollama is listening on loopback and the model is installed. An invalid or unavailable model causes an explicit failure. Omit the model argument to request the deterministic writer.
- **Local API.** Keep the listener on loopback. The operator selects the snapshot at process startup. Requests cannot submit file paths, change the snapshot or initiate sync.

Run the two external checks independently when their prerequisites are available.

```sh
RUN_SEC_SMOKE=1 python -m pytest tests/test_optional.py -k live_sec -rs
RESEARCH_TEST_MODEL=your-installed-model python -m pytest tests/test_optional.py -k live_local_model -rs
```

The SEC test also needs an exported `SEC_USER_AGENT`. Ordinary tests exercise transport, retry, source parsing and model response handling using test doubles.
