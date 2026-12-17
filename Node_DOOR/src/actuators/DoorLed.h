#pragma once

#include <PubSubClient.h>

void beginDoorLed(PubSubClient& client);
void serviceDoorLed(unsigned long now);
void stopDoorLed();
