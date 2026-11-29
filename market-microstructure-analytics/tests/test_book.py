import unittest

from microstructure.book import VenueBook, composite
from microstructure.domain import DataError, MarketEvent, Quote


def event(t, s, kind, payload=None):
    return MarketEvent(t, t, "A", "XNAS", s, kind, payload)


class BookTest(unittest.TestCase):
    def test_lifecycle(self):
        book = VenueBook()
        quote = Quote(10, 12, 1, 1)
        book.apply(event(1, 1, "quote", quote), 5, True)
        self.assertEqual(book.at(7).status, "stale")
        self.assertEqual(book.apply(event(7, 4, "trade"), 5, True), 2)
        self.assertEqual(book.at(7).status, "gap")
        book.apply(event(8, 5, "halt"), 5, True)
        book.apply(event(9, 6, "quote", quote), 5, True)
        self.assertEqual(book.at(9).status, "halted")
        book.apply(event(10, 7, "resume"), 5, True)
        self.assertEqual(book.at(10).status, "awaiting_quote")
        with self.assertRaises(DataError):
            book.apply(event(11, 7, "quote", quote), 5, True)

    def test_consolidation(self):
        a, b = VenueBook(), VenueBook()
        a.apply(event(1, 1, "quote", Quote(10, 14, 1, 2)), 5, True)
        self.assertEqual(composite({"a": a, "b": b}, 1).status, "missing")
        b.apply(event(2, 1, "quote", Quote(10, 13, 3, 4)), 5, True)
        result = composite({"a": a, "b": b}, 2)
        self.assertEqual(result.quote, Quote(10, 13, 4, 4))
        self.assertEqual(result.expires, 6)
