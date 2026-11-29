#include "market.hpp"
#include "catch_amalgamated.hpp"
using namespace gateway;
TEST_CASE("matching, replace and cancel project identically on both sides") {
    SessionJournal broker(":memory:"), oms(":memory:");
    Market market(broker);
    for (auto line : {"v1 NEW A XYZ BUY 100 100.15", "v1 REPLACE B A XYZ BUY 110 99.99",
                      "v1 CANCEL C B XYZ BUY 110"}) {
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
    for (auto line : {"v1 NEW A XYZ SELL 5 99.90", "v1 CANCEL B A XYZ SELL 5",
                      "v1 NEW A XYZ BUY 2 1", "v1 NEW Z OTHER BUY 2 1"})
        market.receive(translate(parse_command(line)));
    auto rows = db.query("SELECT wire FROM replies ORDER BY n");
    REQUIRE(rows.size() == 5);
    CHECK(FIX::Message(rows[2][0]).getHeader().getField(35) == "9");
    CHECK(FIX::Message(rows[3][0]).getHeader().getField(35) == "j");
    CHECK(lookup(db, "A")->status == "2");
    CHECK(lookup(db, "Z")->status == "8");
}
TEST_CASE("out-of-order and conflicting execution reports leave the projection intact") {
    SessionJournal db(":memory:");
    ExecutionReport ack{"O-A", "ACK", "0", "0", {"A", "XYZ", "1"}, "", 100, 0, 100, 0, 0, 0, ""};
    auto fill = ack;
    fill.type = "F";
    fill.exec_id = "TRADE";
    fill.status = "1";
    fill.cumulative = fill.last_shares = 40;
    fill.leaves = 60;
    fill.average_cents = fill.last_cents = 10000;
    CHECK_THROWS_AS(project(db, fill), std::runtime_error);
    REQUIRE(project(db, ack));
    REQUIRE(project(db, fill));
    fill.average_cents = 9999;
    CHECK_THROWS_AS(project(db, fill), std::runtime_error);
    CHECK(lookup(db, "A")->average_cents == 10000);
    CHECK(db.query("SELECT count(*) FROM executions")[0][0] == "2");
}
TEST_CASE("matching conserves whole shares over fixture sizes and both sides") {
    SessionJournal db(":memory:");
    Market market(db);
    for (auto side : {"BUY", "SELL"}) {
        for (int qty : {1, 39, 40, 41, 79, 80, 81, 1000000}) {
            auto q = std::to_string(qty);
            auto id = std::string(side) + q;
            market.receive(
                translate(parse_command("v1 NEW " + id + " XYZ " + side + " " + q +
                                        (side == std::string("BUY") ? " 100.00" : " 99.90"))));
            auto r = lookup(db, id).value();
            CHECK(r.cumulative == std::min(qty, 40));
            CHECK(r.leaves + r.cumulative == qty);
            CHECK(r.status == (qty <= 40 ? "2" : "1"));
        }
    }
}
