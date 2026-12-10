// 6Shooter Arcade Gun Controller — Arduino Nano (57600 baud, 60 Hz)
// Wiring:
//   MPU6050 (GY-521): VCC->5V, GND->GND, SDA->A4, SCL->A5 (mounted upside-down)
//   KY-023 Joystick:  +5V->5V, GND->GND, VRx->A0, VRy->A1, SW->D8 (Duck + Recenter)
//   Trigger Button:   A2 <-> GND (Fire)   [change PIN_FIRE to 2 if still on D2]
//   Pause Switch:     D7 <-> GND (Latching: pushed IN = Paused, pushed OUT = Unpaused)

#include <Wire.h>

const bool DEBUG_SLOW = false; // true = slow readable Serial Monitor, false = 60 Hz live game

const int MPU_ADDR  = 0x68;
const int PIN_FIRE  = A2; // Trigger -> GND
const int PIN_DUCK  = 8;  // Joystick SW -> D8 (Duck + Recenter crosshair)
const int PIN_PAUSE = 7;  // Latching push button -> D7 (LOW = Paused, HIGH = Unpaused)
const int PIN_JOY_X = A0; // Joystick VRx
const int PIN_JOY_Y = A1; // Joystick VRy

const int JOY_DEADZONE = 55; // Smoothly rescaled deadzone around center

bool mpuOk = false;
bool gyroCalibrated = false;
unsigned long lastRetryMs = 0;
unsigned long lastHealthMs = 0;

float gxBias = 0.0f, gyBias = 0.0f, gzBias = 0.0f;
int16_t prevRx = 0, prevRy = 0, prevRz = 0;
int stillFrames = 0;

int joyCenterX = 512, joyCenterY = 512;

bool wakeMPU() {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x6B);
  Wire.write(0x00); // Wake up
  if (Wire.endTransmission(true) != 0) return false;

  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x1B);
  Wire.write(0x08); // +/- 500 deg/s (65.5 LSB/deg/s)
  if (Wire.endTransmission(true) != 0) return false;

  delay(150); // Let MPU6050 gyro oscillator stabilize after waking
  return true;
}

bool checkMPUHealth() {
  // Detect brownout reset (SLEEP bit set in PWR_MGMT_1)
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x6B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(MPU_ADDR, 1, true) != 1) return false;
  byte pwr = Wire.read();
  if (pwr & 0x40) {
    return wakeMPU();
  }
  return true;
}

bool readRawGyro(int16_t &gx, int16_t &gy, int16_t &gz) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x43); // GYRO_XOUT_H
  if (Wire.endTransmission(false) != 0) {
    gx = gy = gz = 0;
    return false;
  }
  if (Wire.requestFrom(MPU_ADDR, 6, true) != 6) {
    gx = gy = gz = 0;
    return false;
  }
  gx = (Wire.read() << 8) | Wire.read();
  gy = (Wire.read() << 8) | Wire.read();
  gz = (Wire.read() << 8) | Wire.read();
  // Reject obvious I2C bus glitch frames (all 0xFF = -1)
  if (gx == -1 && gy == -1 && gz == -1) {
    gx = gy = gz = 0;
    return false;
  }
  return true;
}

void calibrateGyro() {
  long sumX = 0, sumY = 0, sumZ = 0;
  int16_t minX = 32767, maxX = -32768;
  int16_t minY = 32767, maxY = -32768;
  int16_t minZ = 32767, maxZ = -32768;
  int ok = 0;
  for (int i = 0; i < 160; i++) {
    int16_t gx, gy, gz;
    if (readRawGyro(gx, gy, gz)) {
      sumX += gx; sumY += gy; sumZ += gz;
      if (gx < minX) minX = gx; if (gx > maxX) maxX = gx;
      if (gy < minY) minY = gy; if (gy > maxY) maxY = gy;
      if (gz < minZ) minZ = gz; if (gz > maxZ) maxZ = gz;
      ok++;
    }
    delay(4);
  }
  if (ok > 40) {
    float bx = (float)sumX / ok;
    float by = (float)sumY / ok;
    float bz = (float)sumZ / ok;
    // Only lock boot bias if gun was actually still & values are sane;
    // otherwise start at 0 and let stillness auto-zero lock on in 0.3s!
    bool steady = ((maxX - minX) < 600 && (maxY - minY) < 600 && (maxZ - minZ) < 600);
    bool sane   = (fabs(bx) < 2000.0f && fabs(by) < 2000.0f && fabs(bz) < 2000.0f);
    if (steady && sane) {
      gxBias = bx;
      gyBias = by;
      gzBias = bz;
      gyroCalibrated = true;
    }
  }
}

int readAnalogSettled(int pin) {
  // Throwaway read lets the ATmega328P ADC sample-and-hold capacitor settle
  // when switching between 10k-ohm KY-023 potentiometer channels (A0 <-> A1).
  analogRead(pin);
  return analogRead(pin);
}

float normJoy(int raw, int center) {
  int diff = raw - center;
  int adiff = abs(diff);
  if (adiff < JOY_DEADZONE) return 0.0f;
  float span = (diff > 0) ? (float)(1023 - center - JOY_DEADZONE) : (float)(center - JOY_DEADZONE);
  if (span < 100.0f) span = 450.0f;
  float mag = (float)(adiff - JOY_DEADZONE) / span;
  if (mag > 1.0f) mag = 1.0f;
  return (diff > 0) ? mag : -mag;
}

float clampGyro(float v) {
  if (v > 240.0f) return 240.0f;
  if (v < -240.0f) return -240.0f;
  return v;
}

void setup() {
  Serial.begin(57600);
  pinMode(PIN_FIRE, INPUT_PULLUP);
  pinMode(PIN_DUCK, INPUT_PULLUP);
  pinMode(PIN_PAUSE, INPUT_PULLUP);

  Wire.begin();
  Wire.setClock(100000);
  Wire.setWireTimeout(3000, true);

  Serial.println("CALIBRATING...");
  long sumJX = 0, sumJY = 0;
  for (int i = 0; i < 80; i++) {
    sumJX += readAnalogSettled(PIN_JOY_X);
    sumJY += readAnalogSettled(PIN_JOY_Y);
    delay(3);
  }
  int cx = (int)(sumJX / 80);
  int cy = (int)(sumJY / 80);
  // Guard against holding joystick or power dip during boot:
  // only accept center readings near midpoint (430..594), else default 512
  joyCenterX = (cx >= 430 && cx <= 594) ? cx : 512;
  joyCenterY = (cy >= 430 && cy <= 594) ? cy : 512;

  mpuOk = wakeMPU();
  if (mpuOk) calibrateGyro();
  Serial.println("READY");
}

void loop() {
  static unsigned long lastUs = 0;
  unsigned long intervalUs = DEBUG_SLOW ? 250000UL : 16667UL;
  unsigned long nowUs = micros();
  if (nowUs - lastUs < intervalUs) return;
  lastUs = nowUs;

  unsigned long nowMs = millis();
  if (!mpuOk && nowMs - lastRetryMs >= 500) {
    lastRetryMs = nowMs;
    mpuOk = wakeMPU();
    if (mpuOk && !gyroCalibrated) calibrateGyro();
  } else if (mpuOk && nowMs - lastHealthMs >= 1500) {
    lastHealthMs = nowMs;
    if (!checkMPUHealth()) mpuOk = false;
  }

  int16_t rx = 0, ry = 0, rz = 0;
  if (mpuOk) {
    if (!readRawGyro(rx, ry, rz)) {
      mpuOk = false;
      stillFrames = 0;
    }
  }

  // Rate-of-change stillness detector:
  // Even if bias drifted or gun moved during boot, holding the gun still for ~0.3s
  // automatically snaps gxBias/gyBias/gzBias to the true resting reading!
  if (mpuOk) {
    bool steady = (abs(rx - prevRx) < 130 && abs(ry - prevRy) < 130 && abs(rz - prevRz) < 130);
    prevRx = rx; prevRy = ry; prevRz = rz;
    if (steady) {
      if (stillFrames < 100) stillFrames++;
      if (stillFrames >= 18) {
        gxBias = gxBias * 0.85f + rx * 0.15f;
        gyBias = gyBias * 0.85f + ry * 0.15f;
        gzBias = gzBias * 0.85f + rz * 0.15f;
        gyroCalibrated = true;
      }
    } else {
      stillFrames = 0;
    }
  }

  // Raw deg/s (negated for upside-down MPU6050 mount), spike-clamped
  float gx = mpuOk ? clampGyro(-(rx - gxBias) / 65.5f) : 0.0f;
  float gy = mpuOk ? clampGyro(-(ry - gyBias) / 65.5f) : 0.0f;
  float gz = mpuOk ? clampGyro(-(rz - gzBias) / 65.5f) : 0.0f;

  // Deadzone kills micro-jitter so crosshair stays rock solid
  if (fabs(gx) < 2.2f) gx = 0.0f;
  if (fabs(gy) < 2.2f) gy = 0.0f;
  if (fabs(gz) < 2.2f) gz = 0.0f;

  int rawJX = readAnalogSettled(PIN_JOY_X);
  int rawJY = readAnalogSettled(PIN_JOY_Y);
  float jx = 0.0f, jy = 0.0f;
  // Reject simultaneous 0/1023 power-rail disconnect glitches on joystick
  bool joyGlitch = ((rawJX <= 2 && rawJY <= 2) || (rawJX >= 1021 && rawJY >= 1021));
  if (!joyGlitch) {
    jx = normJoy(rawJX, joyCenterX);
    jy = normJoy(rawJY, joyCenterY);
  }

  int fire     = (digitalRead(PIN_FIRE)  == LOW) ? 1 : 0;
  int duck     = (digitalRead(PIN_DUCK)  == LOW) ? 1 : 0;
  int pauseBtn = (digitalRead(PIN_PAUSE) == LOW) ? 1 : 0;

  if (DEBUG_SLOW) {
    Serial.print(mpuOk ? "MPU:OK" : "MPU:WAIT");
    Serial.print(" | GY:");    Serial.print(gy, 1);
    Serial.print(" GZ:");      Serial.print(gz, 1);
    Serial.print(" | JX:");    Serial.print(jx, 2);
    Serial.print(" JY:");      Serial.print(jy, 2);
    Serial.print(" | FIRE:");  Serial.print(fire);
    Serial.print(" DUCK:");    Serial.print(duck);
    Serial.print(" PAUSE:");   Serial.println(pauseBtn);
  } else {
    // Format: GUN <gx> <gy> <gz> <jx> <jy> <fire> <duck> <pause>
    Serial.print("GUN ");
    Serial.print(gx, 2);   Serial.print(' ');
    Serial.print(gy, 2);   Serial.print(' ');
    Serial.print(gz, 2);   Serial.print(' ');
    Serial.print(jx, 2);   Serial.print(' ');
    Serial.print(jy, 2);   Serial.print(' ');
    Serial.print(fire);    Serial.print(' ');
    Serial.print(duck);    Serial.print(' ');
    Serial.println(pauseBtn);
  }
}
