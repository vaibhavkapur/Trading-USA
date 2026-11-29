import unittest
from mm.book import Session, Stream


def header(venue="coinbase"):
    return dict(schema_version=1, product="BTC/USD", venue=venue, source="synthetic",
                tick_usd="1", lot_btc="1", seed=None, entitlement="synthetic", regime="test")


def event(t,seq,snapshot=False):
    return dict(ts_ms=t, frame=dict(channel="l2_data",sequence_num=seq,events=[
        dict(type="snapshot" if snapshot else "update",product_id="BTC-USD",
             updates=[dict(side="bid",price_level="99",new_quantity="2"),
                      dict(side="offer",price_level="101",new_quantity="3")])]))


class BookTests(unittest.TestCase):
    def test_gap_stale_and_recovery(self):
        s = Stream(Session.parse(header()),20)
        for row, expected in [(event(0,0,True),"book"),(event(5,2),"sequence_gap"),
                             (event(6,3),"snapshot_required"),(event(8,0,True),"book"),
                             (event(30,1),"stale_feed"),(event(31,0,True),"book")]:
            self.assertIn(expected," ".join(s.ingest(row)))
        with self.assertRaises(ValueError):
            s.ingest(event(29,1))

    def test_kraken_precision_and_recovery(self):
        import zlib
        s = Stream(Session.parse(header("kraken")),100)
        # checksum text concatenates ask price/size then bid price/size, retaining trailing zeros.
        row = dict(symbol="BTC/USD",bids=[dict(price="99.0",qty="2.00")],
                   asks=[dict(price="101.0",qty="3.00")],checksum=zlib.crc32(b"1010300990200"))
        frame = dict(channel="book",type="snapshot",data=[row])
        self.assertIn("book",s.ingest(dict(ts_ms=0,frame=frame))[0])
        frame["type"]="update"
        row["checksum"]+=1
        self.assertIn("checksum_mismatch",s.ingest(dict(ts_ms=1,frame=frame))[0])
        self.assertFalse(s.book.bids)
        frame["type"]="snapshot"
        row["checksum"]-=1
        self.assertIn("book",s.ingest(dict(ts_ms=2,frame=frame))[0])
