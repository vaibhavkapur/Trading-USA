#include "market.hpp"
#include "catch_amalgamated.hpp"
using namespace gateway;
TEST_CASE("matching, replace and cancel project identically on both sides") {
    SessionJournal broker(":memory:"), oms(":memory:");
    Market market(broker);
    for (auto line : {"v1 NEW A XYZ BUY 100 100.15", "v1 REPLACE B A XYZ BUY 110 99.99",
                      "v1 CANCEL C B XYZ BUY"}) {
        auto m = translate(parse_command(line));
        market.receive(m);
        market.receive(m);
    }
    auto replies = broker.query("SELECT wire FROM replies ORDER BY n");
    REQUIRE(replies.size() == 4);
    for (const auto &row : replies) {
        auto r = ExecutionReport::decode(FIX::Message(row[0]));
        CHECK(project(oms, r));
        CHECK_FALSE(project(oms, r));
    }
    for (auto id : {"A", "B", "C"}) {
        auto r = lookup(oms, id).value();
        CHECK(r.status == "4");
        CHECK(r.cumulative == 40);
        CHECK(r.leaves == 0);
        CHECK(r.average_cents == 10000);
        CHECK(r.client.id == "C");
        CHECK(r.order_id == "O-A");
    }
}
TEST_CASE("filled orders reject cancels and conflicting requests cannot rematch") {
    SessionJournal db(":memory:");
    Market market(db);
    for (auto line : {"v1 NEW A XYZ SELL 5 99.90", "v1 CANCEL B A XYZ SELL", "v1 NEW A XYZ BUY 2 1",
                      "v1 NEW Z OTHER BUY 2 1"})
        market.receive(translate(parse_command(line)));
    auto rows = db.query("SELECT wire FROM replies ORDER BY n");
    REQUIRE(rows.size() == 5);
    CHECK(FIX::Message(rows[2][0]).getHeader().getField(35) == "9");
    CHECK(FIX::Message(rows[3][0]).getHeader().getField(35) == "j");
    CHECK(lookup(db, "A")->status == "2");
    CHECK(lookup(db, "Z")->status == "8");
}
