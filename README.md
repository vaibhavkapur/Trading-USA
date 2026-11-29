# Market Microstructure Analytics

Replay short US equity sessions in event time. The fixture contains two invented symbols on two venues on May 12 and 13, 2025. Regenerate it with `python scripts/generate_fixture.py`. Input prices use integer billionths of a US dollar, sizes use shares and both timestamps use UTC Unix nanoseconds. The supported regular session runs from 09:30 inclusive to 16:00 exclusive in America/New_York on weekdays. Use full regular trading days only. The fixture covers the first ten seconds of each session.

