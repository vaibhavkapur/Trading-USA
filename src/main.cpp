#include "events.hpp"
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
        if (fd < 0 || flock(fd, LOCK_EX | LOCK_NB) != 0)
            throw std::runtime_error("cannot lock session state directory: " + dir.string());
    }
    ~StoreLock() { close(fd); }
};

class FixSession : public FIX::NullApplication {
    FIX::SessionID session;
    std::atomic<bool> online{false};

  public:
    void onCreate(const FIX::SessionID &id) override { session = id; }
    void onLogon(const FIX::SessionID &id) override {
        auto *s = FIX::Session::lookupSession(id);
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
        event(type == "3" ? "session_reject" : "admin",
              {{"type", type},
               {"seq", m.getHeader().getField(34)},
               {"reason", m.isSetField(58) ? m.getField(58) : ""}});
    }
    void command(const std::string &line) {
        if (!online)
            throw std::invalid_argument("session offline");
        if (line != "PING")
            throw std::invalid_argument("unknown command");
        FIX::Message m;
        m.getHeader().setField(35, "1");
        m.setField(112, "oms-ping");
        if (!FIX::Session::sendToTarget(m, session))
            throw std::runtime_error("send failed");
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
    FixSession app;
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
