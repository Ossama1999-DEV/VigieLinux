#include <cstdio>
#include <cmath>

double celsius(int milli_degres);

int main() {
    const int values[] = {12500, -1250, 0, 25345, 60000, -1};
    int failures = 0;
    for (int raw : values) {
        const double actual = celsius(raw);
        if (!std::isfinite(actual) || std::abs(actual - raw * 0.001) > 1e-8) {
            std::printf("FAIL celsius(%d), attendu %.6f, obtenu %.6f\n", raw, raw * 0.001, actual);
            ++failures;
        }
    }
    return failures ? 1 : 0;
}
