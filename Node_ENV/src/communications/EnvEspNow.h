#pragma once

#include "../../../Shared/contracts/EnvReading.h"

bool beginEnvEspNow();
void sendEnvReading(const EnvReading& reading);
