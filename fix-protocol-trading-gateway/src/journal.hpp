#pragma once
#include <initializer_list>
#include <sqlite3.h>
#include <string>
#include <vector>
namespace gateway {
using Row = std::vector<std::string>;
using Rows = std::vector<Row>;
class SessionJournal {
    sqlite3 *db = nullptr;
    friend class Transaction;

  public:
    explicit SessionJournal(const std::string &path);
    ~SessionJournal() { sqlite3_close(db); }
    SessionJournal(const SessionJournal &) = delete;
    SessionJournal &operator=(const SessionJournal &) = delete;
    Rows query(const char *sql, std::initializer_list<std::string> args = {});
};
class Transaction {
    SessionJournal &journal;
    bool active = true;

  public:
    explicit Transaction(SessionJournal &j) : journal(j) { journal.query("BEGIN IMMEDIATE"); }
    ~Transaction() {
        if (active)
            sqlite3_exec(journal.db, "ROLLBACK", nullptr, nullptr, nullptr);
    }
    void commit() {
        journal.query("COMMIT");
        active = false;
    }
};
} // namespace gateway
