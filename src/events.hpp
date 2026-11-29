#pragma once
#include <iomanip>
#include <iostream>
#include <mutex>
#include <quickfix/FieldConvertors.h>
#include <sstream>
#include <string>
#include <utility>

namespace gateway {
using Attributes = std::initializer_list<std::pair<std::string, std::string>>;
inline std::string quote(const std::string &value) {
    std::ostringstream out;
    out << '"';
    for (unsigned char c : value) {
        if (c == '"' || c == '\\')
            out << '\\' << c;
        else if (c < 32 || c >= 127)
            out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << int(c);
        else
            out << c;
    }
    out << '"';
    return out.str();
}
inline void event(const std::string &name, Attributes attrs = {}) {
    static std::mutex lock;
    std::lock_guard guard(lock);
    std::cout << "{\"v\":1,\"utc\":"
              << quote(FIX::UtcTimeStampConvertor::convert(FIX::UtcTimeStamp::now(), 3))
              << ",\"event\":" << quote(name);
    for (const auto &[k, v] : attrs)
        std::cout << ',' << quote(k) << ':' << quote(v);
    std::cout << '}' << std::endl;
}
} // namespace gateway
