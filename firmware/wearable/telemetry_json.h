#pragma once
// Batch data structures and JSON builder (pure C++, no Arduino dependencies so it can be tested on a PC).
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define BATCH_N (SAMPLE_RATE_HZ * BATCH_SECONDS)

struct Row   { uint32_t t; float v[6]; };            // t_ms, ax, ay, az (g), gx, gy, gz (deg/s)
struct Batch {
  uint32_t seq;
  uint32_t boot;
  uint32_t queuedAt;
  uint32_t ts;            // unix seconds at batch end, 0 = clock not synced -> null
  uint16_t n;             // rows actually captured (<= BATCH_N; a failed I2C read leaves a gap)
  Row rows[BATCH_N];
  bool irValid; long ir; long red;  // irValid=false -> null
  int  bpm;               // <=0 -> null
  bool rssiValid; int rssi;
  bool sos;
};

// Returns payload length, or -1 if it does not fit in cap.
inline int buildJson(const Batch &b, char *buf, size_t cap) {
  if (!buf || !cap || b.n>BATCH_N) return -1;
  size_t len = 0;
#define APPEND(...) do { int r_ = snprintf(buf + len, cap - len, __VA_ARGS__); \
    if (r_ < 0 || (size_t)r_ >= cap - len) return -1; len += (size_t)r_; } while (0)
  APPEND("{\"device_id\":\"%s\",\"seq\":%lu,\"boot_id\":\"%08lx\",", DEVICE_ID, (unsigned long)b.seq, (unsigned long)b.boot);
  if (b.ts) APPEND("\"timestamp\":%lu,", (unsigned long)b.ts); else APPEND("\"timestamp\":null,");
  APPEND("\"imu\":{\"sample_rate_hz\":%d,\"samples\":[", SAMPLE_RATE_HZ);
  for (uint16_t i = 0; i < b.n; i++) {
    const Row &r = b.rows[i];
    APPEND("%s[%lu,%.4f,%.4f,%.4f,%.2f,%.2f,%.2f]", i ? "," : "", (unsigned long)r.t,
           r.v[0], r.v[1], r.v[2], r.v[3], r.v[4], r.v[5]);
  }
  APPEND("]},");
  char irS[16], redS[16], bpmS[8];
  if (b.irValid) snprintf(redS, sizeof redS, "%ld", b.red); else strcpy(redS,"null");
  if (b.irValid) snprintf(irS, sizeof irS, "%ld", b.ir); else strcpy(irS, "null");
  if (b.bpm > 0) snprintf(bpmS, sizeof bpmS, "%d", b.bpm); else strcpy(bpmS, "null");
  APPEND("\"ppg\":{\"red\":%s,\"ir\":%s,\"bpm\":%s,\"spo2\":null},", redS, irS, bpmS);
  if (b.rssiValid) APPEND("\"ble\":{\"anchor_id\":\"%s\",\"rssi\":%d},", ANCHOR_ID, b.rssi);
  else             APPEND("\"ble\":{\"anchor_id\":null,\"rssi\":null},");
  APPEND("\"sos\":%s}", b.sos ? "true" : "false");
#undef APPEND
  return (int)len;
}

