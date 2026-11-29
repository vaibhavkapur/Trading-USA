# Earnings Analysis Agent

A local, fiscal-quarter replay of synthetic earnings releases and statements. The manifest records publication instants and amendment lineage. Alder Instruments closes its fiscal year in June.

Run the foundation tests with `PYTHONPATH=src python3 -m unittest discover -s tests`. Python 3.9 or newer is required. All inputs are synthetic.

The extractor reads visible row labels, table captions, basis tags and outlook text from a narrow XHTML dialect. Dollar figures are normalized to USD and per-share values retain their share index. Every observation retains its filing, row anchor and visible evidence.
