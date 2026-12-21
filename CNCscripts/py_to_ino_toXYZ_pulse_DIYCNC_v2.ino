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

//sufacing aluminum @230rpm, use 15mm endmill, 70mm/min: 3200
//engraving aluminum @230rpm, use engraving endmill, 30mm/min: 7400
//working with wood @230rpm, use any endmil, 100mm/min: 2200
/////// INSERT FEED RATE in mm/min
int feedRate = 30; //max 110mm/min

// Pulse timing (Adjust based on your stepper driver microstepping settings)
int stepDel = 222000/feedRate; 
int stepDelayMicros = int(trunc(stepDel));
//sufacing aluminum @230rpm, use 15mm endmill, 70mm/min: 3200
//engraving aluminum @230rpm, use engraving endmill, 30mm/min: 7400
//working with wood @230rpm, use any endmil, 100mm/min: 2200

// math aproximation: stepDelayMicros = 222000/FeedRate
//max in DIYCNC = 222mm/min (=1000 stepDelayMicros)
//normal for miniCNC = 1110mm/min (=200 stepDelayMicros) //note that 200 stepDelay micros is for a different machine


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
      if(axis == 8){ //feed as axis 8
        feedRate = data.substring(commaIndex2 + 1).toInt(); //max 110mm/min
        // Pulse timing (Adjust based on your stepper driver microstepping settings)
        stepDel = 222000/feedRate; 
        stepDelayMicros = int(trunc(stepDel));

        Serial.println("K"); // Send acknowledgment back to Python
      }
      if(axis == 9){ //output as axis 9
        int pinNumber = data.substring(commaIndex2 + 1).toInt(); //pin number
        int digitValue = data.substring(commaIndex1 + 1, commaIndex2).toInt();

        //routine for coolant on at pin13
        if((digitValue==1) && (pinNumber==13)){
          pinMode(pinNumber, OUTPUT); 
          digitalWrite(pinNumber,digitValue);
          delay(400);
        }


        else{
          pinMode(pinNumber, OUTPUT); 
          digitalWrite(pinNumber,digitValue);
        }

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
