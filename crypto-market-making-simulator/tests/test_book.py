import unittest

from mm.book import Session, Stream


def header(venue="coinbase"):
    return dict(
        schema_version=1,
        product="BTC/USD",
        venue=venue,
        source="synthetic",
        tick_usd="1",
        lot_btc="1",
        seed=None,
        entitlement="synthetic",
        regime="test",
    )


def event(t, seq, snapshot=False):
    return dict(
        ts_ms=t,
        frame=dict(
            channel="l2_data",
            sequence_num=seq,
            events=[
                dict(
                    type="snapshot" if snapshot else "update",
                    product_id="BTC-USD",
                    updates=[
                        dict(side="bid", price_level="99", new_quantity="2"),
                        dict(side="offer", price_level="101", new_quantity="3"),
                    ],
                )
            ],
        ),
    )


class BookTests(unittest.TestCase):
    def test_gap_stale_and_recovery(self):
        s = Stream(Session.parse(header()), 20)
        for row, expected in [
            (event(0, 0, True), "book"),
            (event(5, 2), "sequence_gap"),
            (event(6, 3), "snapshot_required"),
            (event(8, 0, True), "book"),
            (event(30, 1), "stale_feed"),
            (event(31, 0, True), "book"),
        ]:
            self.assertIn(expected, " ".join(s.ingest(row)))
        with self.assertRaises(ValueError):
            s.ingest(event(29, 1))

    def test_kraken_precision_and_recovery(self):
        import zlib

        s = Stream(Session.parse(header("kraken")), 100)
        # checksum text concatenates ask price/size then bid price/size, retaining trailing zeros.
        row = dict(
            symbol="BTC/USD",
            bids=[dict(price="99.0", qty="2.00")],
            asks=[dict(price="101.0", qty="3.00")],
            checksum=zlib.crc32(b"1010300990200"),
        )
        frame = dict(channel="book", type="snapshot", data=[row])
        self.assertIn("book", s.ingest(dict(ts_ms=0, frame=frame))[0])
        frame["type"] = "update"
        row["checksum"] += 1
        self.assertIn("checksum_mismatch", s.ingest(dict(ts_ms=1, frame=frame))[0])
        self.assertFalse(s.book.bids)
        frame["type"] = "snapshot"
        row["checksum"] -= 1
        self.assertIn("book", s.ingest(dict(ts_ms=2, frame=frame))[0])

    def test_rejected_frame_publishes_no_partial_book(self):
        s = Stream(Session.parse(header()), 2000)
        row = event(0, 0, True)
        row["frame"]["events"].append(
            dict(
                type="update",
                product_id="BTC-USD",
                updates=[dict(side="bid", price_level="102", new_quantity="1")],
            )
        )
        self.assertEqual(s.ingest(row), ["0 reset empty_or_crossed_book"])
        self.assertFalse(s.book.bids)

    def test_kraken_truncates_depth_and_deletes_zero(self):
        import zlib

        s = Stream(Session.parse(header("kraken")), 100)
        bids = list(range(90, 100))
        asks = list(range(101, 111))

        def crc(b, a):
            raw = "".join(f"{p}1" for p in sorted(a)) + "".join(
                f"{p}1" for p in sorted(b, reverse=True)
            )
            return zlib.crc32(raw.encode())

        def frame(t, kind, b, a, expected):
            row = dict(
                symbol="BTC/USD",
                bids=[dict(price=p, qty=q) for p, q in b],
                asks=[dict(price=p, qty=q) for p, q in a],
                checksum=expected,
            )
            return s.ingest(dict(ts_ms=t, frame=dict(channel="book", type=kind, data=[row])))

        frame(0, "snapshot", [(p, 1) for p in bids], [(p, 1) for p in asks], crc(bids, asks))
        update = frame(1, "update", [(100, 1)], [(101, 0)], crc(bids[1:] + [100], asks[1:]))
        self.assertIn(" book ", update[0])
        self.assertNotIn(90, s.book.bids)
        self.assertNotIn(101, s.book.asks)
