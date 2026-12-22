// Simule une file de trames. Le consommateur traite 24 trames par période.
#include <algorithm>
#include <cstdio>
#include <cstdlib>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    const int capacity = std::atoi(argv[1]);
    if (capacity < 1 || capacity > 4096) return 2;
    constexpr int bursts[] = {8,12,28,36,16,8,32,24,4,12,28,20,12,0};
    int pending = 0, dropped = 0;
    for (int run = 0; run < 100; ++run) {
        for (const int count : bursts) {
            dropped += std::max(0, pending + count - capacity);
            pending = std::max(0, std::min(capacity, pending + count) - 24);
        }
    }
    std::printf("File de %d trames. Pertes %d. Restant %d.\n", capacity, dropped, pending);
    std::printf("VIGIE_SCORE=%d\n", 1000*dropped + capacity);
    return dropped || pending ? 1 : 0;
}
