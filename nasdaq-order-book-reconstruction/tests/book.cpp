#include "book.hpp"
#include <sstream>

int main() {
    using namespace itch;
    BookState book;
    auto apply = [&](Body b) { return book.apply({{' ', 1, 0, 0}, std::move(b)}); };
    book.apply({{'S', 0, 0, 0}, SessionEvent{'O'}});
    apply(Directory{"ALFA"});
    apply(Add{1, 'B', 4000000000U, "ALFA", 10, "DEMO"});
    apply(Add{2, 'B', 4000000000U, "ALFA", 10, ""});
    if (book.top(1).first.shares != 8000000000ULL)
        return 1;
    for (Body b : {Body{Replace{1, 2, 4, 10}}, Body{Cancel{2, 4000000001U}}, Body{Delete{3}}}) {
        try {
            apply(b);
            return 1;
        } catch (const Error &) {
        }
    }
    if (book.open_orders() != 2 || book.top(1).first.shares != 8000000000ULL)
        return 1;
    apply(Replace{1, 3, 4, 10});
    std::ostringstream state;
    book.write_state(state);
    if (state.str() != "stock\t1\tALFA\nB\t10\t2\t4000000000\t\nB\t10\t3\t4\tDEMO\n")
        return 1;
    apply(Cancel{2, 4000000000U});
    apply(Delete{3});
    if (book.open_orders() || book.top(1).first.price)
        return 1;
}
