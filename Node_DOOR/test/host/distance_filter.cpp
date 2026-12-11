// Host test: g++ -std=c++17 Node_DOOR/test/host/distance_filter.cpp Node_DOOR/src/sensors/DoorDistance.cpp -o distance_filter_test
#include "../../src/sensors/DoorDistance.h"

#include <algorithm>
#include <cassert>
#include <cstdio>

int main() {
    // Samples arrive every 20 ms; 1100 mV is 60 cm.
    assert(filteredDistanceCm(1100) < 0);  // No distance until the window is full.
    for (int i = 0; i < 20; ++i) {
        filteredDistanceCm(1100);
    }

    // Sharp bursts: a bad sensor frame lasting 3 samples every 10 samples, both directions.
    float low = 150.0f;
    float high = 20.0f;
    for (int i = 0; i < 200; ++i) {
        const int phase = i % 10;
        const int mv = phase < 3 ? (i % 20 < 10 ? 2400 : 350) : 1100 + (i % 3 - 1) * 20;
        const float distance = filteredDistanceCm(mv);
        low = std::min(low, distance);
        high = std::max(high, distance);
    }
    std::printf("Stationary trace with spikes: %.1f cm peak-to-peak\n", high - low);
    std::fflush(stdout);
    assert(high - low < 3.0f);

    int samples = 0;
    while (samples++ < 15 && filteredDistanceCm(1550) > 50.0f) {}
    assert(samples <= 15);  // A real move from 60 to 40 cm shows within 300 ms.

    samples = 0;
    while (samples++ < 15 && filteredDistanceCm(300) <= maximumDoorDistanceCm) {}
    assert(samples <= 15);  // Clear doorway can rearm.

    for (int i = 0; i < 15; ++i) {
        filteredDistanceCm(2800);
    }
    assert(!isDoorDistanceInRange(filteredDistanceCm(2800)));  // Invalid ADC is not a distance.
}
