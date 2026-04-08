#include <avr/eeprom.h>

// Arduino UNO servo sorting + camera indicator LED controller.

const int SERVO_SMALL_PIN = 9;
const int SERVO_MEDIUM_PIN = 10;
const int SERVO_LARGE_PIN = 11;
const int LED_PIN = 13;

// --- Custom EEPROM Library ---
class CustomEEPROM {
public:
  uint8_t read(int address) {
    return eeprom_read_byte((unsigned char *)address);
  }
  void update(int address, uint8_t value) {
    eeprom_update_byte((unsigned char *)address, value);
  }
};
CustomEEPROM myEEPROM;

// --- Custom Servo Library (Software PWM) ---
class CustomServo {
private:
  int pin;
  unsigned int pulseWidth;
  bool isAttached;

public:
  CustomServo() : pin(-1), pulseWidth(1500), isAttached(false) {}

  void attach(int p) {
    pin = p;
    pinMode(pin, OUTPUT);
    isAttached = true;
  }

  void write(int angle) {
    angle = constrain(angle, 0, 180);
    pulseWidth = map(angle, 0, 180, 544, 2400);
  }

  bool attached() { return isAttached; }
  int getPin() { return pin; }
  unsigned int getPulseWidth() { return pulseWidth; }
};

CustomServo servoSmall;
CustomServo servoMedium;
CustomServo servoLarge;

struct ServoConfig {
  int open_angle;
  int close_angle;
  int open_ms;
  int close_ms;
};

ServoConfig servo1_config = {10, 90, 500, 500};
ServoConfig servo2_config = {90, 90, 500, 500};
ServoConfig servo3_config = {170, 90, 500, 500};
int ledState = LOW;

String line = "";

// Forward declaration
void handleSerial();

// ---------------- Servo PWM Pump ----------------
void pumpServos() {
  static unsigned long lastPulse = 0;
  unsigned long now = micros();

  if (now - lastPulse >= 20000) {
    lastPulse = now;

    if (servoSmall.attached()) {
      digitalWrite(servoSmall.getPin(), HIGH);
      delayMicroseconds(servoSmall.getPulseWidth());
      digitalWrite(servoSmall.getPin(), LOW);
    }

    if (servoMedium.attached()) {
      digitalWrite(servoMedium.getPin(), HIGH);
      delayMicroseconds(servoMedium.getPulseWidth());
      digitalWrite(servoMedium.getPin(), LOW);
    }

    if (servoLarge.attached()) {
      digitalWrite(servoLarge.getPin(), HIGH);
      delayMicroseconds(servoLarge.getPulseWidth());
      digitalWrite(servoLarge.getPin(), LOW);
    }
  }
}

// ---------------- Non-blocking Delay ----------------
void servoDelay(unsigned long delayms) {
  unsigned long start = millis();
  do {
    pumpServos();
    handleSerial();
  } while (millis() - start < delayms);
}

// ---------------- EEPROM ----------------
void loadConfig() {
  if (myEEPROM.read(0) == 0xA5) {
    servo1_config.open_angle = myEEPROM.read(1);
    servo1_config.close_angle = myEEPROM.read(2);
    servo1_config.open_ms = myEEPROM.read(3) | (myEEPROM.read(4) << 8);
    servo1_config.close_ms = myEEPROM.read(5) | (myEEPROM.read(6) << 8);
    servo2_config.open_angle = myEEPROM.read(7);
    servo2_config.close_angle = myEEPROM.read(8);
    servo2_config.open_ms = myEEPROM.read(9) | (myEEPROM.read(10) << 8);
    servo2_config.close_ms = myEEPROM.read(11) | (myEEPROM.read(12) << 8);
    servo3_config.open_angle = myEEPROM.read(13);
    servo3_config.close_angle = myEEPROM.read(14);
    servo3_config.open_ms = myEEPROM.read(15) | (myEEPROM.read(16) << 8);
    servo3_config.close_ms = myEEPROM.read(17) | (myEEPROM.read(18) << 8);
    ledState = myEEPROM.read(19) == 1 ? HIGH : LOW;
  }
}

void saveConfig() {
  myEEPROM.update(0, 0xA5);
  myEEPROM.update(1, constrain(servo1_config.open_angle, 0, 180));
  myEEPROM.update(2, constrain(servo1_config.close_angle, 0, 180));
  myEEPROM.update(3, lowByte(servo1_config.open_ms));
  myEEPROM.update(4, highByte(servo1_config.open_ms));
  myEEPROM.update(5, lowByte(servo1_config.close_ms));
  myEEPROM.update(6, highByte(servo1_config.close_ms));
  myEEPROM.update(7, constrain(servo2_config.open_angle, 0, 180));
  myEEPROM.update(8, constrain(servo2_config.close_angle, 0, 180));
  myEEPROM.update(9, lowByte(servo2_config.open_ms));
  myEEPROM.update(10, highByte(servo2_config.open_ms));
  myEEPROM.update(11, lowByte(servo2_config.close_ms));
  myEEPROM.update(12, highByte(servo2_config.close_ms));
  myEEPROM.update(13, constrain(servo3_config.open_angle, 0, 180));
  myEEPROM.update(14, constrain(servo3_config.close_angle, 0, 180));
  myEEPROM.update(15, lowByte(servo3_config.open_ms));
  myEEPROM.update(16, highByte(servo3_config.open_ms));
  myEEPROM.update(17, lowByte(servo3_config.close_ms));
  myEEPROM.update(18, highByte(servo3_config.close_ms));
  myEEPROM.update(19, ledState == HIGH ? 1 : 0);
}

// ---------------- STATUS ----------------
void sendStatus(const String &text) {
  Serial.print("STATUS:");
  Serial.println(text);
}

// ---------------- Servo Movement ----------------
void moveServo(CustomServo &servo, int angle, int delayms) {
  angle = constrain(angle, 0, 180);
  servo.write(angle);
  servoDelay(delayms);

  servo.write(90);  // return center
  servoDelay(delayms);
}

void moveServoOpenClose(CustomServo &servo, ServoConfig &config) {
  // Move to open position
  servo.write(config.open_angle);
  servoDelay(config.open_ms);

  // Move to close position
  servo.write(config.close_angle);
  servoDelay(config.close_ms);
}

// ---------------- LED ----------------
void setLed(bool on) {
  ledState = on ? HIGH : LOW;
  digitalWrite(LED_PIN, ledState);
  saveConfig();
  sendStatus(on ? "LED ON" : "LED OFF");
}

// ---------------- Command Parser ----------------
void applyCommand(const String &cmd) {

  if (cmd == "SERVO1") {
    moveServoOpenClose(servoSmall, servo1_config);
    sendStatus("Servo1 open/close done");

  } else if (cmd == "SERVO2") {
    moveServoOpenClose(servoMedium, servo2_config);
    sendStatus("Servo2 open/close done");

  } else if (cmd == "SERVO3") {
    moveServoOpenClose(servoLarge, servo3_config);
    sendStatus("Servo3 open/close done");

  } else if (cmd.startsWith("TEST_SERVO1_OPEN")) {
    servoSmall.write(servo1_config.open_angle);
    servoDelay(servo1_config.open_ms);
    servoSmall.write(servo1_config.close_angle);
    servoDelay(servo1_config.close_ms);
    sendStatus("Test servo1 open done");

  } else if (cmd.startsWith("TEST_SERVO1_CLOSE")) {
    servoSmall.write(servo1_config.close_angle);
    servoDelay(servo1_config.close_ms);
    sendStatus("Test servo1 close done");

  } else if (cmd.startsWith("TEST_SERVO2_OPEN")) {
    servoMedium.write(servo2_config.open_angle);
    servoDelay(servo2_config.open_ms);
    servoMedium.write(servo2_config.close_angle);
    servoDelay(servo2_config.close_ms);
    sendStatus("Test servo2 open done");

  } else if (cmd.startsWith("TEST_SERVO2_CLOSE")) {
    servoMedium.write(servo2_config.close_angle);
    servoDelay(servo2_config.close_ms);
    sendStatus("Test servo2 close done");

  } else if (cmd.startsWith("TEST_SERVO3_OPEN")) {
    servoLarge.write(servo3_config.open_angle);
    servoDelay(servo3_config.open_ms);
    servoLarge.write(servo3_config.close_angle);
    servoDelay(servo3_config.close_ms);
    sendStatus("Test servo3 open done");

  } else if (cmd.startsWith("TEST_SERVO3_CLOSE")) {
    servoLarge.write(servo3_config.close_angle);
    servoDelay(servo3_config.close_ms);
    sendStatus("Test servo3 close done");

  } else if (cmd.startsWith("SERVO_SMALL:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    if (c1 > 0 && c2 > c1) {
      int angle = cmd.substring(c1 + 1, c2).toInt();
      int ms = cmd.substring(c2 + 1).toInt();
      moveServo(servoSmall, angle, ms);
      sendStatus("Test servo small done");
    }

  } else if (cmd.startsWith("SERVO_MEDIUM:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    if (c1 > 0 && c2 > c1) {
      int angle = cmd.substring(c1 + 1, c2).toInt();
      int ms = cmd.substring(c2 + 1).toInt();
      moveServo(servoMedium, angle, ms);
      sendStatus("Test servo medium done");
    }

  } else if (cmd.startsWith("SERVO_LARGE:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    if (c1 > 0 && c2 > c1) {
      int angle = cmd.substring(c1 + 1, c2).toInt();
      int ms = cmd.substring(c2 + 1).toInt();
      moveServo(servoLarge, angle, ms);
      sendStatus("Test servo large done");
    }

  } else if (cmd.startsWith("SERVO:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    if (c1 > 0 && c2 > c1) {
      int angle = cmd.substring(c1 + 1, c2).toInt();
      int ms = cmd.substring(c2 + 1).toInt();
      servoSmall.write(angle);
      servoMedium.write(angle);
      servoLarge.write(angle);
      servoDelay(ms);
      sendStatus("Test center done");
    }

  } else if (cmd.startsWith("MAP1:")) {
    String data = cmd.substring(5);
    int c1 = data.indexOf(',');
    int c2 = data.indexOf(',', c1 + 1);
    int c3 = data.indexOf(',', c2 + 1);

    if (c1 > 0 && c2 > c1 && c3 > c2) {
      servo1_config.open_angle = constrain(data.substring(0, c1).toInt(), 0, 180);
      servo1_config.close_angle = constrain(data.substring(c1 + 1, c2).toInt(), 0, 180);
      servo1_config.open_ms = constrain(data.substring(c2 + 1, c3).toInt(), 0, 2000);
      servo1_config.close_ms = constrain(data.substring(c3 + 1).toInt(), 0, 2000);

      saveConfig();
      sendStatus("Servo1 config updated");
    }

  } else if (cmd.startsWith("MAP2:")) {
    String data = cmd.substring(5);
    int c1 = data.indexOf(',');
    int c2 = data.indexOf(',', c1 + 1);
    int c3 = data.indexOf(',', c2 + 1);

    if (c1 > 0 && c2 > c1 && c3 > c2) {
      servo2_config.open_angle = constrain(data.substring(0, c1).toInt(), 0, 180);
      servo2_config.close_angle = constrain(data.substring(c1 + 1, c2).toInt(), 0, 180);
      servo2_config.open_ms = constrain(data.substring(c2 + 1, c3).toInt(), 0, 2000);
      servo2_config.close_ms = constrain(data.substring(c3 + 1).toInt(), 0, 2000);

      saveConfig();
      sendStatus("Servo2 config updated");
    }

  } else if (cmd.startsWith("MAP3:")) {
    String data = cmd.substring(5);
    int c1 = data.indexOf(',');
    int c2 = data.indexOf(',', c1 + 1);
    int c3 = data.indexOf(',', c2 + 1);

    if (c1 > 0 && c2 > c1 && c3 > c2) {
      servo3_config.open_angle = constrain(data.substring(0, c1).toInt(), 0, 180);
      servo3_config.close_angle = constrain(data.substring(c1 + 1, c2).toInt(), 0, 180);
      servo3_config.open_ms = constrain(data.substring(c2 + 1, c3).toInt(), 0, 2000);
      servo3_config.close_ms = constrain(data.substring(c3 + 1).toInt(), 0, 2000);

      saveConfig();
      sendStatus("Servo3 config updated");
    }

  } else if (cmd.startsWith("LED:")) {

    String state = cmd.substring(4);
    state.toUpperCase();

    if (state == "ON") {
      setLed(true);
    } else if (state == "OFF") {
      setLed(false);
    } else {
      sendStatus("Unknown LED command");
    }

  } else if (cmd == "CENTER") {
    servoSmall.write(90);
    servoMedium.write(90);
    servoLarge.write(90);
    servoDelay(300);
    sendStatus("Moved center");
  }
}

// ---------------- Setup ----------------
void setup() {
  Serial.begin(115200);

  servoSmall.attach(SERVO_SMALL_PIN);
  servoMedium.attach(SERVO_MEDIUM_PIN);
  servoLarge.attach(SERVO_LARGE_PIN);

  pinMode(LED_PIN, OUTPUT);

  servoSmall.write(90);
  servoMedium.write(90);
  servoLarge.write(90);

  loadConfig();
  digitalWrite(LED_PIN, ledState);

  sendStatus("UNO servo ready");
}

// ---------------- Serial ----------------
void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();

    if (c == '\n' || c == '\r') {
      if (line.length() > 0) {
        applyCommand(line);
        line = "";
      }
    } else {
      line += c;
    }
  }
}

// ---------------- Loop ----------------
void loop() {
  handleSerial();
  pumpServos();
}