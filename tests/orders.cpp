#include "orders.hpp"
#include "catch_amalgamated.hpp"
using namespace gateway;
TEST_CASE("canonical requests round-trip through FIX 4.4") {
    for (auto line : {"v1 NEW A XYZ BUY 100 123.45", "v1 REPLACE B A XYZ BUY 110 122.00",
                      "v1 CANCEL C B XYZ BUY 110"}) {
        auto wire = translate(parse_command(line));
        auto replay = translate(decode_request(wire));
        for (int tag : {11, 41, 55, 54, 38, 44, 40})
            CHECK(optional(wire, tag) == optional(replay, tag));
    }
}
TEST_CASE("decimal prices round-trip exactly") {
    for (int value = 0; value < 100000; value += 17)
        REQUIRE(cents(price(value)) == value);
    for (auto bad : {"-1", "", "1.", "1.001", "1e4", ".9", "1.-1", "1000000"})
        CHECK_THROWS_AS(cents(bad), std::invalid_argument);
}
TEST_CASE("reject unsupported and ambiguous orders") {
    for (auto line :
         {"v2 NEW A XYZ BUY 2 1", "v1 NEW A XYZ SHORT 2 1", "v1 NEW A XYZ BUY 0 1",
          "v1 NEW A XYZ BUY 1 0", "v1 CANCEL B A XYZ BUY extra", "v1 NEW A XYZ BUY 1.5 10"})
        CHECK_THROWS_AS(parse_command(line), std::invalid_argument);
    auto m = translate(parse_command("v1 NEW A XYZ BUY 10 10.25"));
    m.removeField(44);
    CHECK_THROWS_AS(decode_request(m), FIX::FieldNotFound);
    m.setField(40, "1");
    CHECK_THROWS_AS(decode_request(m), std::invalid_argument);
}
