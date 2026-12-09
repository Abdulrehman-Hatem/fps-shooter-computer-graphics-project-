// 6Shooter Arcade Gun Controller — Arduino Nano (57600 baud, 60 Hz)
// Wiring:
//   MPU6050 (GY-521): VCC->5V, GND->GND, SDA->A4, SCL->A5
//   KY-023 Joystick:  +5V->5V, GND->GND, VRx->A0, VRy->A1, SW->D4 (Pause)
//   Trigger Button:   D2 <-> GND (Fire)
//   Side Button:      D3 <-> GND (Duck / Cover)
// Tip: Hold Duck (D3) + Click Joystick (D4) together in-game to recenter crosshair!

#include <Wire.h>

const int MPU_ADDR = 0x68;

const int PIN_FIRE = 2;   // Trigger button -> GND
const int PIN_DUCK = 3;   // Side Duck button -> GND
const int PIN_PAUSE = 4;  // Joystick SW click -> GND
const int PIN_JOY_X = A0; // Joystick VRx
const int PIN_JOY_Y = A1; // Joystick VRy

float gxBias = 0.0f, gyBias = 0.0f, gzBias = 0.0f;
int joyCenterX = 512, joyCenterY = 512;

void readRawGyro(int16_t &gx, int16_t &gy, int16_t &gz) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x43); // GYRO_XOUT_H
  Wire.endTransmission(false);
  Wire.requestFrom(MPU_ADDR, 6, true);
  if (Wire.available() == 6) {
    gx = (Wire.read() << 8) | Wire.read();
    gy = (Wire.read() << 8) | Wire.read();
    gz = (Wire.read() << 8) | Wire.read();
  } else {
    gx = gy = gz = 0;
  }
}

float normJoy(int raw, int center) {
  int diff = raw - center;
  if (abs(diff) < 55) return 0.0f; // clean center deadzone
  float v = (float)diff / 512.0f;
  if (v > 1.0f) v = 1.0f;
  if (v < -1.0f) v = -1.0f;
  return v;
}

void setup() {
  Serial.begin(57600);
  pinMode(PIN_FIRE, INPUT_PULLUP);
  pinMode(PIN_DUCK, INPUT_PULLUP);
  pinMode(PIN_PAUSE, INPUT_PULLUP);

  Wire.begin();
  Wire.setClock(100000);

  // Wake up MPU6050
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x6B);
  Wire.write(0x00);
  Wire.endTransmission(true);

  // Gyro +/- 500 deg/s (65.5 LSB/deg/s)
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x1B);
  Wire.write(0x08);
  Wire.endTransmission(true);

  // Auto-calibrate ~1s on boot (keep gun/breadboard still!)
  Serial.println("CALIBRATING...");
  long sumX = 0, sumY = 0, sumZ = 0;
  long sumJX = 0, sumJY = 0;
  const int SAMPLES = 250;
  for (int i = 0; i < SAMPLES; i++) {
    int16_t gx, gy, gz;
    readRawGyro(gx, gy, gz);
    sumX += gx;
    sumY += gy;
    sumZ += gz;
    sumJX += analogRead(PIN_JOY_X);
    sumJY += analogRead(PIN_JOY_Y);
    delay(4);
  }
  gxBias = (float)sumX / SAMPLES;
  gyBias = (float)sumY / SAMPLES;
  gzBias = (float)sumZ / SAMPLES;
  joyCenterX = (int)(sumJX / SAMPLES);
  joyCenterY = (int)(sumJY / SAMPLES);
  Serial.println("READY");
}

void loop() {
  static unsigned long lastUs = 0;
  unsigned long now = micros();
  if (now - lastUs < 16667) return; // 60 Hz smooth stream
  lastUs = now;

  int16_t rx, ry, rz;
  readRawGyro(rx, ry, rz);

  float gx = (rx - gxBias) / 65.5f;
  float gy = (ry - gyBias) / 65.5f;
  float gz = (rz - gzBias) / 65.5f;
  if (fabs(gx) < 0.8f) gx = 0.0f;
  if (fabs(gy) < 0.8f) gy = 0.0f;
  if (fabs(gz) < 0.8f) gz = 0.0f;

  float jx = normJoy(analogRead(PIN_JOY_X), joyCenterX);
  float jy = normJoy(analogRead(PIN_JOY_Y), joyCenterY);

  int fire = (digitalRead(PIN_FIRE) == LOW) ? 1 : 0;
  int duck = (digitalRead(PIN_DUCK) == LOW) ? 1 : 0;
  int pauseBtn = (digitalRead(PIN_PAUSE) == LOW) ? 1 : 0;

  // Format: GUN <gx> <gy> <gz> <jx> <jy> <fire> <duck> <pause>
  Serial.print("GUN ");
  Serial.print(gx, 2); Serial.print(' ');
  Serial.print(gy, 2); Serial.print(' ');
  Serial.print(gz, 2); Serial.print(' ');
  Serial.print(jx, 2); Serial.print(' ');
  Serial.print(jy, 2); Serial.print(' ');
  Serial.print(fire);  Serial.print(' ');
  Serial.print(duck);  Serial.print(' ');
  Serial.println(pauseBtn);
}
