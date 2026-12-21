/*
Signal	Arduino Uno Pin	Pin Type
X Axis Step	Digital Pin A4	OUTPUT
X Axis Dir	Digital Pin A5	OUTPUT
Y Axis Step	Digital Pin A2	OUTPUT
Y Axis Dir	Digital Pin A3	OUTPUT
Z Axis Step	Analog Pin A0	OUTPUT
Z Axis Dir	Analog Pin A1	OUTPUT*/

//  Pinout for Arduino Uno
const int stepPins[3] = {A4, A2, A0}; // X=0, Y=1, Z=2
const int dirPins[3]  = {A5, A3, A1}; // X=0, Y=1, Z=2
const int enablePin   = 8;         // Active LOW to enable stepper drivers

// Pulse timing (Adjust based on your stepper driver microstepping settings)
const int stepDelayMicros = 200; //original 200 for mini CNC 


void setup() {
  Serial.begin(115200);
  
  pinMode(enablePin, OUTPUT);
  digitalWrite(enablePin, LOW); // Enable drivers
  
  for(int i = 0; i < 3; i++) {
    pinMode(stepPins[i], OUTPUT);
    pinMode(dirPins[i], OUTPUT);
    digitalWrite(stepPins[i], LOW);
  }
  
  Serial.println("READY");
}

void loop() {
  if (Serial.available() > 0) {
    // Read the incoming packet until the newline character
    String data = Serial.readStringUntil('\n');
    data.trim();

    // Parse the packet: format "Axis,Dir,Steps" (e.g., "2,1,5")
    int commaIndex1 = data.indexOf(',');
    int commaIndex2 = data.indexOf(',', commaIndex1 + 1);

    if (commaIndex1 > 0 && commaIndex2 > 0) {
      int axis = data.substring(0, commaIndex1).toInt();
      int dir = data.substring(commaIndex1 + 1, commaIndex2).toInt();
      long steps = data.substring(commaIndex2 + 1).toInt();

      // Validate axis bounds (0=X, 1=Y, 2=Z)
      if (axis >= 0 && axis <= 2) {
        executeMove(axis, dir, steps);
        Serial.println("K"); // Send acknowledgment back to Python
      }
    }
  }
}

// Blocks and generates hardware pulses
void executeMove(int axis, int dir, long steps) {
  digitalWrite(dirPins[axis], dir);
  
  for(long i = 0; i < steps; i++) {
    digitalWrite(stepPins[axis], HIGH);
    delayMicroseconds(stepDelayMicros);
    digitalWrite(stepPins[axis], LOW);
    delayMicroseconds(stepDelayMicros);
  }
}
