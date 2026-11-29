# Earnings Analysis Agent

A local, fiscal-quarter replay of synthetic earnings releases and statements. The manifest records publication instants and amendment lineage. Alder Instruments closes its fiscal year in June.

Run the foundation tests with `PYTHONPATH=src python3 -m unittest discover -s tests`. Python 3.9 or newer is required. All inputs are synthetic.

The extractor reads visible row labels, table captions, basis tags and outlook text from a narrow XHTML dialect. Dollar figures are normalized to USD and per-share values retain their share index. Every observation retains its filing, row anchor and visible evidence.

Quarter comparisons align fiscal keys and accounting basis. Cumulative operating flows can be differenced within a fiscal year. EPS uses the stated split index, and growth rates require a positive prior value. The optional local consensus import requires an entitled snapshot dated strictly before release.

Event snapshots are computed in publication order. A later amendment affects subsequent comparisons. Cited change summaries flag restatements and contradictions between supported management claims and amounts in the tables.
