#include "events.hpp"
#include "market.hpp"
#include <atomic>
#include <charconv>
#include <csignal>
#include <fcntl.h>
#include <filesystem>
#include <fstream>
#include <quickfix/Application.h>
#include <quickfix/FileLog.h>
#include <quickfix/FileStore.h>
#include <quickfix/Session.h>
#include <quickfix/SocketAcceptor.h>
#include <quickfix/SocketInitiator.h>
#include <sys/file.h>
#include <unistd.h>

namespace fs = std::filesystem;
namespace gateway {
class StoreLock {
    int fd;

  public:
    explicit StoreLock(const fs::path &dir)
        : fd(open((dir / "session.lock").c_str(), O_CREAT | O_RDWR, 0600)) {
        if (fd < 0)
            throw std::runtime_error("cannot open session lock");
        if (flock(fd, LOCK_EX | LOCK_NB) != 0) {
            close(fd);
            throw std::runtime_error("cannot lock session state directory: " + dir.string());
        }
    }
    ~StoreLock() { close(fd); }
};

class FixSession : public FIX::NullApplication {
    FIX::SessionID session;
    std::atomic<bool> online{false};

    bool broker;
    SessionJournal journal;
    Market market;
    std::mutex projection;
    std::atomic<unsigned> logons{0}, reports{0}, duplicates{0}, rejected{0};
    void drain() {
        for (const auto &row :
             journal.query("SELECT n,wire FROM replies WHERE pending=1 ORDER BY n")) {
            FIX::Message reply(row[1]);
            if (!FIX::Session::sendToTarget(reply, session)) {
                event("send_deferred", {{"outbox", row[0]}});
                return;
            }
            journal.query("UPDATE replies SET pending=0 WHERE n=?", {row[0]});
        }
    }
    static void describe(const std::string &name, const ExecutionReport &r) {
        event(name, {{"order", r.order_id},
                     {"id", r.client.id},
                     {"original", r.original},
                     {"exec", r.exec_id},
                     {"type", r.type},
                     {"status", r.status},
                     {"cum", std::to_string(r.cumulative)},
                     {"leaves", std::to_string(r.leaves)},
                     {"avg", price(r.average_cents)},
                     {"reason", r.reason}});
    }
    [[noreturn]] static void fail(const std::exception &e) {
        event("fatal", {{"reason", e.what()}});
        std::_Exit(2); // Stop before the engine acknowledges an unjournaled application message.
    }

  public:
    FixSession(bool broker, const fs::path &dir)
        : broker(broker), journal((dir / "business.sqlite").string()), market(journal) {}
    void onCreate(const FIX::SessionID &id) override { session = id; }
    void onLogon(const FIX::SessionID &id) override {
        auto *s = FIX::Session::lookupSession(id);
        ++logons;
        if (broker) {
            try {
                drain();
            } catch (const std::exception &e) {
                fail(e);
            }
        }
        online = true;
        event("logon", {{"session", id.toString()},
                        {"next_send", std::to_string(s->getExpectedSenderNum())},
                        {"next_receive", std::to_string(s->getExpectedTargetNum())}});
    }
    void onLogout(const FIX::SessionID &) override {
        online = false;
        event("logout");
    }
    void fromAdmin(const FIX::Message &m, const FIX::SessionID &) override {
        auto type = m.getHeader().getField(35);
        if (type == "3")
            ++rejected;
        event(type == "3" ? "session_reject" : "admin",
              {{"type", type},
               {"seq", m.getHeader().getField(34)},
               {"reason", m.isSetField(58) ? m.getField(58) : ""}});
    }
    void fromApp(const FIX::Message &m, const FIX::SessionID &) override {
        try {
            if (broker) {
                market.receive(m);
                drain();
                return;
            }
            const auto type = m.getHeader().getField(35);
            if (type == "9" || type == "j") {
                ++rejected;
                event(type == "9" ? "cancel_reject" : "business_reject",
                      {{"id", optional(m, type == "9" ? 11 : 379)}, {"reason", optional(m, 58)}});
            } else if (type == "8") {
                auto r = ExecutionReport::decode(m);
                std::lock_guard guard(projection);
                bool fresh = project(journal, r);
                if (fresh) {
                    ++reports;
                    if (r.type == "8")
                        ++rejected;
                } else
                    ++duplicates;
                describe(fresh ? "execution" : "duplicate", r);
            } else
                throw FIX::UnsupportedMessageType();
        } catch (const FIX::FieldNotFound &) {
            throw;
        } catch (const FIX::UnsupportedMessageType &) {
            throw;
        } catch (const std::exception &e) {
            fail(e);
        }
    }
    void command(const std::string &line) {
        if (line == "METRICS") {
            event("metrics", {{"logons", std::to_string(logons.load())},
                              {"reports", std::to_string(reports.load())},
                              {"duplicates", std::to_string(duplicates.load())},
                              {"rejects", std::to_string(rejected.load())}});
            return;
        }
        if (!broker && line.starts_with("STATUS ")) {
            std::lock_guard guard(projection);
            auto r = lookup(journal, line.substr(7));
            if (!r)
                throw std::invalid_argument("unknown client ID");
            describe("status", *r);
            return;
        }
        if (!online)
            throw std::invalid_argument("session offline");
        FIX::Message m;
        if (line == "PING") {
            m = message("1");
            m.setField(112, "oms-ping");
        } else {
            if (broker)
                throw std::invalid_argument("submit orders at initiator");
            m = translate(parse_command(line));
        }
        if (!FIX::Session::sendToTarget(m, session))
            event("send_uncertain", {{"id", optional(m, 11)}});
    }
};
template <typename Engine>
void serve(FixSession &app, FIX::FileStoreFactory &store, FIX::SessionSettings &settings,
           FIX::FileLogFactory &logs) {
    Engine engine(app, store, settings, logs);
    engine.start();
    event("started");
    for (std::string line; std::getline(std::cin, line) && line != "QUIT";) {
        try {
            app.command(line);
        } catch (const std::invalid_argument &e) {
            event("command_error", {{"reason", e.what()}});
        }
    }
    engine.stop();
}
int run(int argc, char **argv) {
    if (argc != 4)
        throw std::invalid_argument("usage: gateway acceptor|initiator STATE_ROOT PORT");
    const std::string role = argv[1], port = argv[3];
    int number{};
    auto [end, err] = std::from_chars(port.data(), port.data() + port.size(), number);
    if (err != std::errc{} || *end || number < 1 || number > 65535)
        throw std::invalid_argument("invalid port");
    bool broker = role == "acceptor";
    if (!broker && role != "initiator")
        throw std::invalid_argument("invalid role");
    const auto dir = fs::absolute(argv[2]) / role;
    fs::create_directories(dir);
    StoreLock lock(dir);
    const std::string prefix = broker ? "FIX.4.4-SIM-OMS." : "FIX.4.4-OMS-SIM.";
    int present = fs::exists(dir / "business.sqlite");
    for (auto suffix : {"body", "header", "seqnums", "session"})
        present += fs::exists(dir / (prefix + suffix));
    if (present != 0 && present != 5)
        throw std::runtime_error("incomplete session store: restore the full role directory");
    if (present && fs::file_size(dir / "business.sqlite") == 0)
        throw std::runtime_error("empty business journal");
    std::ifstream base(fs::path(RESOURCE_DIR) / "session.cfg");
    if (!base)
        throw std::runtime_error("missing session.cfg");
    std::stringstream config;
    config << base.rdbuf() << "\nDataDictionary=" << (fs::path(RESOURCE_DIR) / "FIX44.xml").string()
           << "\nConnectionType=" << role << "\nSocketAcceptPort=" << number
           << "\nSocketConnectPort=" << number << "\nSocketConnectHost=127.0.0.1\n"
           << "[SESSION]\nSenderCompID=" << (broker ? "SIM" : "OMS")
           << "\nTargetCompID=" << (broker ? "OMS" : "SIM") << '\n';
    FIX::SessionSettings settings(config);
    FIX::FileStoreFactory store(dir.string());
    FIX::FileLogFactory logs(dir.string());
    FixSession app(broker, dir);
    if (broker)
        serve<FIX::SocketAcceptor>(app, store, settings, logs);
    else
        serve<FIX::SocketInitiator>(app, store, settings, logs);
    return 0;
}
} // namespace gateway
int main(int argc, char **argv) {
    std::signal(SIGPIPE, SIG_IGN);
    try {
        return gateway::run(argc, argv);
    } catch (const std::exception &e) {
        gateway::event("fatal", {{"reason", e.what()}});
        return 1;
    }
}
