#include <AccelStepper.h>
#include <EEPROM.h>
#include <Servo.h>

#define X_STEP_PIN 2
#define X_DIR_PIN 5
#define Y_STEP_PIN 3
#define Y_DIR_PIN 6
#define Z_STEP_PIN 4
#define Z_DIR_PIN 7
#define ENABLE_PIN 8
#define PROBE_PIN A0
#define SUCTION_PIN 12
#define VALVE_PIN A3
#define PUMP_POWER_PIN 13
#define SERVO_PIN 9
#define AUX_POWER_PIN A2

AccelStepper stepperX(AccelStepper::DRIVER, X_STEP_PIN, X_DIR_PIN);
AccelStepper stepperY(AccelStepper::DRIVER, Y_STEP_PIN, Y_DIR_PIN);
AccelStepper stepperZ(AccelStepper::DRIVER, Z_STEP_PIN, Z_DIR_PIN);

Servo servo;
int servoAngle1 = 0;
int servoAngle2 = 90;

float stepsPerMM_X, stepsPerMM_Y, stepsPerMM_Z;
float acceleration = 4000.0;
bool motionInProgress = false;
bool relativeMode = false;

struct AxisLimits {
  float minX, maxX;
  float minY, maxY;
  float minZ, maxZ;
};

AxisLimits axisLimits = {0, 100, 0, 100, 0, 100}; // Default limits

void saveStepsPerMM() {
  EEPROM.put(0, stepsPerMM_X);
  EEPROM.put(4, stepsPerMM_Y);
  EEPROM.put(8, stepsPerMM_Z);
}

void loadStepsPerMM() {
  EEPROM.get(0, stepsPerMM_X);
  EEPROM.get(4, stepsPerMM_Y);
  EEPROM.get(8, stepsPerMM_Z);
  if (isnan(stepsPerMM_X) || stepsPerMM_X <= 0) stepsPerMM_X = 80.0;
  if (isnan(stepsPerMM_Y) || stepsPerMM_Y <= 0) stepsPerMM_Y = 80.0;
  if (isnan(stepsPerMM_Z) || stepsPerMM_Z <= 0) stepsPerMM_Z = 400.0;
}

void saveAxisLimits() {
  EEPROM.put(12, axisLimits);
}

void loadAxisLimits() {
  EEPROM.get(12, axisLimits);
  if (isnan(axisLimits.minX) || isnan(axisLimits.maxX)) axisLimits = {0, 100, 0, 100, 0, 100};
}

bool isDestinationValid(float x, float y, float z) {
  return x >= axisLimits.minX && x <= axisLimits.maxX &&
         y >= axisLimits.minY && y <= axisLimits.maxY &&
         z >= axisLimits.minZ && z <= axisLimits.maxZ;
}

void setup() {
  Serial.begin(115200);
  pinMode(ENABLE_PIN, OUTPUT);
  digitalWrite(ENABLE_PIN, LOW);
  pinMode(PROBE_PIN, INPUT_PULLUP);
  pinMode(SUCTION_PIN, OUTPUT);
  digitalWrite(SUCTION_PIN, LOW);
  pinMode(LED_BUILTIN, OUTPUT);
  pinMode(VALVE_PIN, OUTPUT);
  digitalWrite(VALVE_PIN, HIGH);
  pinMode(AUX_POWER_PIN, INPUT);
  
  servo.attach(SERVO_PIN);
  
  loadStepsPerMM();
  loadAxisLimits();
  stepperX.setAcceleration(acceleration);
  stepperY.setAcceleration(acceleration);
  stepperZ.setAcceleration(acceleration);

  Serial.print("Steps/mm X="); Serial.println(stepsPerMM_X);
  Serial.print("Steps/mm Y="); Serial.println(stepsPerMM_Y);
  Serial.print("Steps/mm Z="); Serial.println(stepsPerMM_Z);
}

void moveTo(float x, float y, float z, float feed) {
  if (!isDestinationValid(x, y, z)) {
    Serial.println("ERR - Invalid Destination");
    return;
  }

  // Convert target positions to steps.
  long targetX = x * stepsPerMM_X;
  long targetY = y * stepsPerMM_Y;
  long targetZ = z * stepsPerMM_Z;

  // Calculate the delta (distance to move) for each axis.
  long deltaX = targetX - stepperX.currentPosition();
  long deltaY = targetY - stepperY.currentPosition();
  long deltaZ = targetZ - stepperZ.currentPosition();

  // If no movement is needed, return early.
  if (deltaX == 0 && deltaY == 0 && deltaZ == 0) {
    Serial.println("OK - No move needed");
    return;
  }

  // Calculate the Euclidean distance of the move in millimeters.
  float moveDistance = sqrt(
    sq((float)deltaX / stepsPerMM_X) +
    sq((float)deltaY / stepsPerMM_Y) +
    sq((float)deltaZ / stepsPerMM_Z)
  );

  // Calculate the total move duration based on the feed rate.
  float feed_mm_per_sec = feed / 60.0;
  float moveDuration = moveDistance / feed_mm_per_sec;

  // Calculate the speed for each axis in steps per second.
  float speedX = abs(deltaX) / moveDuration;
  float speedY = abs(deltaY) / moveDuration;
  float speedZ = abs(deltaZ) / moveDuration;

  // Determine the dominant axis (the one with the longest distance).
  float maxDistance = max(max(abs(deltaX), abs(deltaY)), abs(deltaZ));

  // Calculate the acceleration for each axis.
  float accelX = (maxDistance == abs(deltaX)) ? acceleration : (acceleration * abs(deltaX) / maxDistance);
  float accelY = (maxDistance == abs(deltaY)) ? acceleration : (acceleration * abs(deltaY) / maxDistance);
  float accelZ = (maxDistance == abs(deltaZ)) ? acceleration : (acceleration * abs(deltaZ) / maxDistance);

  // Set the acceleration for each axis.
  stepperX.setAcceleration(accelX);
  stepperY.setAcceleration(accelY);
  stepperZ.setAcceleration(accelZ);

  // Set the maximum speed and target position for each axis.
  if (deltaX != 0) { stepperX.setMaxSpeed(speedX); stepperX.moveTo(targetX); }
  if (deltaY != 0) { stepperY.setMaxSpeed(speedY); stepperY.moveTo(targetY); }
  if (deltaZ != 0) { stepperZ.setMaxSpeed(speedZ); stepperZ.moveTo(targetZ); }

  // Indicate that motion is in progress.
  motionInProgress = true;
  Serial.println("OK - Move started");
}

float getValue(String &cmd, char key, float fallback) {
  int i = cmd.indexOf(key);
  if (i == -1) return fallback;
  int end = i + 1;
  while (end < cmd.length() && (isDigit(cmd[end]) || cmd[end] == '.' || cmd[end] == '-')) end++;
  return cmd.substring(i + 1, end).toFloat();
}

void processGCode(String cmd) {
  cmd.trim();

  if (cmd.startsWith("G91")) { relativeMode = true; Serial.println("OK - Relative mode"); return; }
  if (cmd.startsWith("G90")) { relativeMode = false; Serial.println("OK - Absolute mode"); return; }

  if (cmd.startsWith("G1")) {
    float x = stepperX.currentPosition() / stepsPerMM_X;
    float y = stepperY.currentPosition() / stepsPerMM_Y;
    float z = stepperZ.currentPosition() / stepsPerMM_Z;
    float f = getValue(cmd, 'F', 4000.0);

    if (cmd.indexOf('X') >= 0) {
      float xVal = getValue(cmd, 'X', 0);
      x = relativeMode ? x + xVal : xVal;
    }
    if (cmd.indexOf('Y') >= 0) {
      float yVal = getValue(cmd, 'Y', 0);
      y = relativeMode ? y + yVal : yVal;
    }
    if (cmd.indexOf('Z') >= 0) {
      float zVal = getValue(cmd, 'Z', 0);
      z = relativeMode ? z + zVal : zVal;
    }

    moveTo(x, y, z, f);
    return;
  }

  if (cmd.startsWith("G54")) { stepperX.setCurrentPosition(0); stepperY.setCurrentPosition(0); stepperZ.setCurrentPosition(0); Serial.println("OK - Position zeroed"); return; }

  if (cmd.startsWith("G28")) { moveTo(0, 0, 0, 8000); return; }

  if (cmd.startsWith("G92")) {
    if (cmd.indexOf('X') >= 0) stepperX.setCurrentPosition(getValue(cmd, 'X', 0) * stepsPerMM_X);
    if (cmd.indexOf('Y') >= 0) stepperY.setCurrentPosition(getValue(cmd, 'Y', 0) * stepsPerMM_Y);
    if (cmd.indexOf('Z') >= 0) stepperZ.setCurrentPosition(getValue(cmd, 'Z', 0) * stepsPerMM_Z);
    Serial.println("OK - G92 position set"); return;
  }

  if (cmd.startsWith("M200")) { digitalWrite(SUCTION_PIN, HIGH); Serial.println("OK - Suction ON"); return; }
  if (cmd.startsWith("M201")) { digitalWrite(SUCTION_PIN, LOW); digitalWrite(VALVE_PIN, LOW); delay(500); digitalWrite(VALVE_PIN, HIGH); Serial.println("OK - Suction OFF"); return; }

  if (cmd.startsWith("M230")) { digitalWrite(PUMP_POWER_PIN, HIGH); Serial.println("OK - Pump Power HIGH"); return; }
  if (cmd.startsWith("M231")) { digitalWrite(PUMP_POWER_PIN, LOW); Serial.println("OK - Pump Power LOW"); return; }

  if (cmd.startsWith("M600")) { pinMode(AUX_POWER_PIN, OUTPUT); digitalWrite(AUX_POWER_PIN, LOW); Serial.println("OK - Auxilary Power ON"); return; }
  if (cmd.startsWith("M601")) { pinMode(AUX_POWER_PIN, INPUT); Serial.println("OK - Auxilary Power OFF"); return; }


  if (cmd.startsWith("M210")) { servo.write(servoAngle1); Serial.println("OK - Servo DOWN"); return; }
  if (cmd.startsWith("M211")) { servo.write(servoAngle2); Serial.println("OK - Servo UP"); return; }

  if (cmd.startsWith("G100")) {
    float xTarget = getValue(cmd, 'X', stepperX.currentPosition());
    float speed = getValue(cmd, 'F', 4000.0);

    if (!isDestinationValid(xTarget, stepperY.currentPosition() / stepsPerMM_Y, stepperZ.currentPosition() / stepsPerMM_Z)) {
      Serial.println("ERR - Invalid Destination");
      return;
    }

    long targetSteps = xTarget * stepsPerMM_X;
    long startPosition = stepperX.currentPosition();
    stepperX.setMaxSpeed(speed);
    stepperX.setAcceleration(acceleration);
    stepperX.moveTo(targetSteps);
    motionInProgress = true;

    bool lastProbeState = digitalRead(PROBE_PIN);
    bool probeHit = false;

    while (stepperX.distanceToGo() != 0) {
      stepperX.run();
      bool currentProbeState = digitalRead(PROBE_PIN);

      if (lastProbeState == HIGH && currentProbeState == LOW) {
        stepperX.stop();
        stepperX.setCurrentPosition(stepperX.currentPosition());
        Serial.println("Probe Complete");
        motionInProgress = false;
        probeHit = true;
        return;
      }

      lastProbeState = currentProbeState;

      // Check if the travel distance exceeds 1mm without triggering the probe.
      if (stepperX.currentPosition() == targetSteps) {
        stepperX.stop();
        Serial.println("Probe Not Hit 1");
        motionInProgress = false;
        return;
      }
    }

    if (!probeHit) {
      Serial.println("Probe Not Hit 2");
    } else {
      Serial.println("Probe Complete");
    }

    motionInProgress = false;
    return;
  }

  if (cmd.startsWith("M18") || cmd.startsWith("M84")) { digitalWrite(ENABLE_PIN, HIGH); Serial.println("OK - Drivers disabled"); return; }

  if (cmd.startsWith("M19") || cmd.startsWith("M85")) { digitalWrite(ENABLE_PIN, LOW); Serial.println("OK - Drivers Enabled"); return; }

  if (cmd.startsWith("SSETX")) { stepsPerMM_X = cmd.substring(5).toFloat(); saveStepsPerMM(); Serial.println("OK - SSETX saved"); return; }
  if (cmd.startsWith("SSETY")) { stepsPerMM_Y = cmd.substring(5).toFloat(); saveStepsPerMM(); Serial.println("OK - SSETY saved"); return; }
  if (cmd.startsWith("SSETZ")) { stepsPerMM_Z = cmd.substring(5).toFloat(); saveStepsPerMM(); Serial.println("OK - SSETZ saved"); return; }

  if (cmd.startsWith("ACC")) { acceleration = cmd.substring(3).toFloat(); Serial.println("OK - Acceleration Set"); return; }

  if (cmd.startsWith("DEBUG")) {
    Serial.print("POS X="); Serial.print(stepperX.currentPosition() / stepsPerMM_X);
    Serial.print(" Y="); Serial.print(stepperY.currentPosition() / stepsPerMM_Y);
    Serial.print(" Z="); Serial.println(stepperZ.currentPosition() / stepsPerMM_Z); return;
  }

  // Custom instructions for setting axis limits
  if (cmd.startsWith("LSETXP")) { axisLimits.maxX = cmd.substring(6).toFloat(); saveAxisLimits(); Serial.println("OK - X positive limit set"); return; }
  if (cmd.startsWith("LSETXN")) { axisLimits.minX = cmd.substring(6).toFloat(); saveAxisLimits(); Serial.println("OK - X negative limit set"); return; }
  if (cmd.startsWith("LSETYP")) { axisLimits.maxY = cmd.substring(6).toFloat(); saveAxisLimits(); Serial.println("OK - Y positive limit set"); return; }
  if (cmd.startsWith("LSETYN")) { axisLimits.minY = cmd.substring(6).toFloat(); saveAxisLimits(); Serial.println("OK - Y negative limit set"); return; }
  if (cmd.startsWith("LSETZP")) { axisLimits.maxZ = cmd.substring(6).toFloat(); saveAxisLimits(); Serial.println("OK - Z positive limit set"); return; }
  if (cmd.startsWith("LSETZN")) { axisLimits.minZ = cmd.substring(6).toFloat(); saveAxisLimits(); Serial.println("OK - Z negative limit set"); return; }

  // Print all EEPROM values
  if (cmd.startsWith("CALLIST")) {
    Serial.println("EEPROM Values:");
    Serial.print("Steps/mm X="); Serial.println(stepsPerMM_X);
    Serial.print("Steps/mm Y="); Serial.println(stepsPerMM_Y);
    Serial.print("Steps/mm Z="); Serial.println(stepsPerMM_Z);
    Serial.print("Axis Limits - X: ["); Serial.print(axisLimits.minX); Serial.print(", "); Serial.print(axisLimits.maxX); Serial.println("]");
    Serial.print("Axis Limits - Y: ["); Serial.print(axisLimits.minY); Serial.print(", "); Serial.print(axisLimits.maxY); Serial.println("]");
    Serial.print("Axis Limits - Z: ["); Serial.print(axisLimits.minZ); Serial.print(", "); Serial.print(axisLimits.maxZ); Serial.println("]");
    return;
  }

  Serial.println("ERR - Unknown instruction");
}

void loop() {
  static String input;

  if (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { processGCode(input); input = ""; } else input += c;
  }

  if (motionInProgress) {
    stepperX.run(); stepperY.run(); stepperZ.run();
    if (stepperX.distanceToGo() == 0 && stepperY.distanceToGo() == 0 && stepperZ.distanceToGo() == 0) {
      motionInProgress = false;
      Serial.println("OK - Move complete");
    }
  }
}