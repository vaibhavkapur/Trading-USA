#include "journal.hpp"
#include <memory>
#include <stdexcept>
namespace gateway {
Rows SessionJournal::query(const char *sql, std::initializer_list<std::string> args) {
    sqlite3_stmt *raw = nullptr;
    auto check = [&](int rc) {
        if (rc != SQLITE_OK)
            throw std::runtime_error(sqlite3_errmsg(db));
    };
    check(sqlite3_prepare_v2(db, sql, -1, &raw, nullptr));
    std::unique_ptr<sqlite3_stmt, decltype(&sqlite3_finalize)> stmt(raw, sqlite3_finalize);
    int i = 1;
    for (const auto &s : args)
        check(sqlite3_bind_text(raw, i++, s.data(), static_cast<int>(s.size()), SQLITE_TRANSIENT));
    Rows rows;
    int rc;
    while ((rc = sqlite3_step(raw)) == SQLITE_ROW) {
        Row row;
        for (int col = 0; col < sqlite3_column_count(raw); ++col) {
            auto *data = sqlite3_column_text(raw, col);
            row.emplace_back(data ? reinterpret_cast<const char *>(data) : "",
                             sqlite3_column_bytes(raw, col));
        }
        rows.push_back(std::move(row));
    }
    if (rc != SQLITE_DONE)
        throw std::runtime_error(sqlite3_errmsg(db));
    return rows;
}
SessionJournal::SessionJournal(const std::string &path) {
    try {
        if (sqlite3_open(path.c_str(), &db) != SQLITE_OK)
            throw std::runtime_error(sqlite3_errmsg(db));
        query("PRAGMA synchronous=FULL");
        Transaction tx(*this);
        auto version = query("PRAGMA user_version").at(0).at(0);
        if (version == "0") {
            query("CREATE TABLE requests(id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL)");
            query("CREATE TABLE replies(n INTEGER PRIMARY KEY, owner TEXT, wire TEXT NOT NULL, "
                  "pending INTEGER NOT NULL)");
            query("CREATE INDEX replies_owner ON replies(owner)");
            query("CREATE INDEX pending_replies ON replies(n) WHERE pending=1");
            query("CREATE TABLE orders(root TEXT PRIMARY KEY, wire TEXT NOT NULL)");
            query("CREATE TABLE aliases(client TEXT PRIMARY KEY, root TEXT NOT NULL)");
            query("CREATE TABLE executions(exec TEXT PRIMARY KEY, fingerprint TEXT NOT NULL)");
            query("PRAGMA user_version=1");
        } else if (version != "1")
            throw std::runtime_error("unsupported journal schema " + version);
        tx.commit();
    } catch (...) {
        sqlite3_close(db);
        throw;
    }
}
} // namespace gateway
