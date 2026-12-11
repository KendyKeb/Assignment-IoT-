#include "DoorDistance.h"

#include <algorithm>
#include <array>
#include <cmath>

namespace {

struct CalibrationPoint {
    int voltageMv;
    int distanceCm;
};

// Mốc tham khảo GP2Y0A02YK0F từ https://github.com/weifengdq/Sharp_GP2Y0A
// Đo lại các mốc trên mạch thật khi hiệu chuẩn.
constexpr CalibrationPoint calibration[] = {
    {2500, 20}, {2000, 30}, {1550, 40}, {1250, 50},
    {1100, 60}, {850, 70},  {800, 80},  {730, 90},
    {700, 100}, {650, 110}, {600, 120}, {500, 130},
    {450, 140}, {400, 150},
};

constexpr int calibrationPointCount = sizeof(calibration) / sizeof(calibration[0]);

float voltageToCm(float voltageMv) {
    for (int i = 1; i < calibrationPointCount; ++i) {
        const auto& nearPoint = calibration[i - 1];
        const auto& farPoint = calibration[i];
        if (voltageMv <= nearPoint.voltageMv && voltageMv >= farPoint.voltageMv) {
            const float fraction = (nearPoint.voltageMv - voltageMv) /
                                   (nearPoint.voltageMv - farPoint.voltageMv);
            return nearPoint.distanceCm + fraction * (farPoint.distanceCm - nearPoint.distanceCm);
        }
    }

    if (voltageMv > 0 && voltageMv < calibration[calibrationPointCount - 1].voltageMv) {
        // A low signal can mean the doorway is clear. Keep it outside the display range.
        return maximumDoorDistanceCm + 1.0f;
    }
    return -1.0f;
}

constexpr std::size_t windowSize = 11;  // ~220 ms at 20 ms; a bad Sharp frame spans ~2 samples.

float median(std::array<float, windowSize> values) {
    std::nth_element(values.begin(), values.begin() + windowSize / 2, values.end());
    return values[windowSize / 2];
}

} // namespace

float filteredDistanceCm(int voltageMv) {
    static std::array<float, windowSize> window{};
    static std::size_t next = 0;
    static std::size_t count = 0;
    static float smoothedCm = -1.0f;

    window[next] = voltageMv;
    next = (next + 1) % windowSize;
    if (count < windowSize) {
        ++count;
        return -1.0f;
    }

    // Hampel filter: a sample more than 3 scaled MADs from the window median is replaced by
    // the median. The floor handles MAD = 0 on a flat signal; the ceiling stops dense spikes
    // from inflating MAD until they pass as real readings.
    const float windowMedian = median(window);
    std::array<float, windowSize> deviations{};
    for (std::size_t i = 0; i < windowSize; ++i) {
        deviations[i] = std::fabs(window[i] - windowMedian);
    }
    const float limitMv = std::clamp(3.0f * 1.4826f * median(deviations), 30.0f, 150.0f);
    const float cleanMv = std::fabs(voltageMv - windowMedian) > limitMv ? windowMedian : voltageMv;

    const float measuredCm = voltageToCm(cleanMv);
    if (isDoorDistanceInRange(measuredCm) && isDoorDistanceInRange(smoothedCm)) {
        smoothedCm += 0.3f * (measuredCm - smoothedCm);
    } else {
        // Keep out-of-range readings out of the average, including the clear-door sentinel.
        smoothedCm = measuredCm;
    }
    return smoothedCm;
}
