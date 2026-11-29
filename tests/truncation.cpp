#include "replay.hpp"
#include <fstream>
#include <iterator>
#include <sstream>
int main(int argc, char **argv) {
    if (argc != 2)
        return 1;
    std::ifstream file(argv[1], std::ios::binary);
    std::string full{std::istreambuf_iterator<char>(file), {}};
    if (full.empty())
        return 1;
    for (size_t n = 0; n < full.size(); ++n) {
        std::istringstream input(full.substr(0, n));
        try {
            itch::replay(input, nullptr);
            return 1;
        } catch (const itch::ReplayError &e) {
            if (e.offset > n || e.sequence < 1)
                return 1;
        }
    }
}
