// Arduino-ESP32. Utiliser une carte de développement réservée aux essais.
// 0 = mesures réelles, 1 = coupure, 2 = blocage, 3 = redémarrage simulé,
// 4 = mémoire basse simulée, 5 = trame illisible. Cycle de 30 émissions.
#ifndef VIGIE_SCENARIO
#define VIGIE_SCENARIO 0
#endif
#if VIGIE_SCENARIO < 0 || VIGIE_SCENARIO > 5
#error "VIGIE_SCENARIO doit être compris entre 0 et 5"
#endif

#include <Arduino.h>
#include <esp_system.h>
#include <esp_timer.h>
#include <stdint.h>
#include <stdio.h>

static void vigieTick() {
  static int64_t next_us = 0;
  static uint32_t count = 0;
  static char line[160];
  const int64_t now = esp_timer_get_time();
  if (now < next_us) return;
  next_us = now + 1000000LL;

  const uint32_t tick = count++;
  const uint32_t phase = tick % 30;
  const bool fault = phase >= 8 && phase < 18;
  if (fault && VIGIE_SCENARIO == 1) return;
  if (fault && VIGIE_SCENARIO == 2) {
    Serial.println(line);  // Rejouer le même message, y compris son horodatage.
    return;
  }
  if (fault && VIGIE_SCENARIO == 5) {
    Serial.println("VIGIE1 {\"seq\":");
    return;
  }

  uint32_t seq = tick;
  uint64_t uptime_ms = now / 1000;
  if (VIGIE_SCENARIO == 3 && tick >= 8) {
    seq = (tick - 8) % 30;
    uptime_ms = seq * 1000ULL;  // Aucune réinitialisation de la carte.
  }
  const uint32_t heap = fault && VIGIE_SCENARIO == 4 ? 8192 : esp_get_free_heap_size();
  const int n = snprintf(line, sizeof(line),
      "VIGIE1 {\"seq\":%lu,\"uptime_ms\":%llu,\"heap\":%lu,\"reset\":%d,\"test\":%d}",
      static_cast<unsigned long>(seq), static_cast<unsigned long long>(uptime_ms),
      static_cast<unsigned long>(heap), static_cast<int>(esp_reset_reason()), VIGIE_SCENARIO);
  if (n > 0 && n < static_cast<int>(sizeof(line))) Serial.println(line);
}

void setup() {
  Serial.begin(115200);
}

void loop() {
  // Dans l'application à surveiller, appeler vigieTick() après le travail utile.
  vigieTick();
  delay(10);
}
