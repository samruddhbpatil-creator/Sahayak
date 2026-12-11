// SahayaK - MPU6050 -> USB serial at 50 Hz. No external libraries needed.
// Wiring: VCC->3V3, GND->GND, SDA->GPIO21, SCL->GPIO22, AD0->GND.
// Output lines: t_ms,ax,ay,az,gx,gy,gz   (accel in g, gyro in deg/s)
#include <Wire.h>

const uint8_t MPU = 0x68;
const uint32_t PERIOD_US = 20000;          // 50 Hz
const float ACC_LSB = 4096.0;              // +/-8 g
const float GYR_LSB = 32.8;                // +/-1000 deg/s
float gOff[3] = {0, 0, 0};

void writeReg(uint8_t r, uint8_t v) { Wire.beginTransmission(MPU); Wire.write(r); Wire.write(v); Wire.endTransmission(); }

bool readRaw(int16_t *d) {                 // d[0..2]=acc, d[3]=temp, d[4..6]=gyro
  Wire.beginTransmission(MPU); Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((int)MPU, 14) != 14) return false;
  for (int i = 0; i < 7; i++) { int16_t hi = Wire.read(); d[i] = (hi << 8) | Wire.read(); }
  return true;
}

void setup() {
  Serial.begin(115200);
  Wire.begin(21, 22); Wire.setClock(400000);
  writeReg(0x6B, 0x00);                    // wake up
  writeReg(0x1A, 0x03);                    // low-pass filter ~44 Hz
  writeReg(0x1B, 0x10);                    // gyro +/-1000 deg/s
  writeReg(0x1C, 0x10);                    // accel +/-8 g
  delay(100);
  Serial.println("# Calibrating gyro: keep the sensor still for 2 s...");
  int16_t d[7]; double s[3] = {0, 0, 0}; int n = 0;
  for (int i = 0; i < 100; i++) { if (readRaw(d)) { for (int k = 0; k < 3; k++) s[k] += d[4 + k]; n++; } delay(20); }
  if (n == 0) { Serial.println("# ERROR: MPU6050 not responding. Check wiring."); }
  else for (int k = 0; k < 3; k++) gOff[k] = s[k] / n;
  Serial.println("# t_ms,ax,ay,az,gx,gy,gz");
}

void loop() {
  static uint32_t next = micros();
  while ((int32_t)(micros() - next) < 0) {}   // wait for the exact tick
  next += PERIOD_US;
  int16_t d[7];
  if (!readRaw(d)) return;
  Serial.printf("%lu,%.4f,%.4f,%.4f,%.2f,%.2f,%.2f\n", millis(),
                d[0] / ACC_LSB, d[1] / ACC_LSB, d[2] / ACC_LSB,
                (d[4] - gOff[0]) / GYR_LSB, (d[5] - gOff[1]) / GYR_LSB, (d[6] - gOff[2]) / GYR_LSB);
}
