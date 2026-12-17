#pragma once

constexpr int minimumDoorDistanceCm = 20;
constexpr int maximumDoorDistanceCm = 150;
constexpr int doorRearmMarginCm = 5;

constexpr bool isDoorDistanceInRange(float distanceCm) {
    return distanceCm >= minimumDoorDistanceCm && distanceCm <= maximumDoorDistanceCm;
}

float filteredDistanceCm(int voltageMv);
