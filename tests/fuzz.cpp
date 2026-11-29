#include "replay.hpp"
#include <sstream>

extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t *data, size_t size) {
    try {
        itch::decode({data, size});
    } catch (const itch::Error &) {
    }
    std::istringstream stream(std::string(reinterpret_cast<const char *>(data), size));
    try {
        itch::replay(stream, nullptr);
    } catch (const itch::ReplayError &) {
    }
    return 0;
}
