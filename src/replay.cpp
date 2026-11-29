#include "replay.hpp"
#include <iomanip>
#include <streambuf>

namespace itch {
namespace {
struct Hash {
    std::uint64_t value = 0xcbf29ce484222325ULL;
    void add(std::uint8_t byte) { value = (value ^ byte) * 0x100000001b3ULL; }
};
class HashBuffer : public std::streambuf {
  public:
    Hash hash;

  protected:
    int_type overflow(int_type c) override {
        if (!traits_type::eq_int_type(c, traits_type::eof()))
            hash.add(static_cast<std::uint8_t>(c));
        return traits_type::not_eof(c);
    }
};
void write_quote(std::ostream &out, const Quote &q) {
    if (q.price)
        out << *q.price;
    else
        out << '-';
    out << '\t' << q.shares;
}
void emit(std::ostream &out, const BookState &book, std::uint64_t seq, const Message &m,
          bool changed) {
    auto prefix = [&](const char *tag) -> std::ostream & {
        return out << tag << '\t' << seq << '\t' << m.header.ns << '\t' << m.header.type << '\t'
                   << m.header.locate << '\t';
    };
    if (changed) {
        prefix("top") << book.symbol(m.header.locate) << '\t';
        const auto [bid, ask] = book.top(m.header.locate);
        write_quote(out, bid);
        out << '\t';
        write_quote(out, ask);
    } else if (auto *s = std::get_if<SessionEvent>(&m.body)) {
        prefix("session") << s->code;
    } else if (auto *r = std::get_if<Directory>(&m.body)) {
        prefix("directory") << r->symbol;
    } else if (auto *t = std::get_if<Trade>(&m.body)) {
        prefix("trade") << t->symbol << '\t' << t->shares << '\t' << t->price << '\t' << t->match;
    } else if (auto *b = std::get_if<Break>(&m.body)) {
        prefix("break") << book.symbol(m.header.locate) << '\t' << b->match;
    } else
        return;
    out << '\n';
}
} // namespace

ReplayCheckpoint replay(std::istream &input, std::ostream *events,
                        std::optional<std::uint64_t> expected_hash) {
    FrameReader reader(input);
    BookState book;
    Hash file;
    std::uint64_t seq = 0, start = 0;
    if (events)
        *events << "itch-replay\t1\n";
    try {
        while (true) {
            start = reader.offset();
            const auto bytes = reader.next();
            if (!bytes)
                break;
            auto m = decode(*bytes);
            bool changed = book.apply(m);
            file.add(0); // The pinned schema fits in one low length byte.
            file.add(static_cast<std::uint8_t>(bytes->size()));
            for (auto byte : *bytes)
                file.add(byte);
            ++seq;
            if (events)
                emit(*events, book, seq, m, changed);
        }
        book.finish();
        file.add(0);
        file.add(0);
        if (expected_hash && *expected_hash != file.value)
            throw Error("file_hash_mismatch");
    } catch (const Error &e) {
        throw ReplayError(e.what(), seq + 1, start);
    }
    HashBuffer state;
    std::ostream sink(&state);
    book.write_state(sink);
    return {seq, reader.offset(), book.open_orders(), book.skipped(), file.value, state.hash.value};
}
void write_checkpoint(std::ostream &out, const ReplayCheckpoint &c) {
    out << "checkpoint\t" << c.messages << '\t' << c.bytes << '\t' << c.open_orders << '\t'
        << c.skipped << '\t' << std::hex << std::setfill('0') << std::setw(16) << c.file_hash
        << '\t' << std::setw(16) << c.state_hash << std::dec << '\n';
}
} // namespace itch
