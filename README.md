# Market Microstructure Analytics

Replay short US equity sessions in event time. The fixture contains two invented symbols on two venues on May 12 and 13, 2025. Regenerate it with `python scripts/generate_fixture.py`. Input prices use integer billionths of a US dollar, sizes use shares and both timestamps use UTC Unix nanoseconds. The supported regular session runs from 09:30 inclusive to 16:00 exclusive in America/New_York on weekdays. Use full regular trading days only. The fixture covers the first ten seconds of each session.


The historical adapter uses a separately supplied Databento key, one XNAS.ITCH symbol and an explicit per-request USD estimate cap. The replay stores normalized records in Parquet. Sequence gaps invalidate a local book until a full top-of-book snapshot arrives. A halt requires an explicit resume and a new snapshot.

The replay computes event-weighted L1 spread, displayed depth, imbalance, microprice, trailing signed volume and realized log-return volatility. Trade rows label the sign as feed-supplied, inferred by quote rule, or unknown. The composite requires valid fresh quotes from every declared venue and sums tied best-side sizes.
