/*
  Nano 33 IoT — HX711 + DS18B20 combo (non‑blocking + remote tare)
  ----------------------------------------------------------------
  Streams CSV: temp_C, raw_force_N, compensated_force_N  (one line per loop)

  Protocol from Raspberry Pi → Arduino (USB‑Serial):
    - Send "T" or "tare" followed by newline → Arduino performs scale.tare();
      replies one‑shot "# TARE_OK" right after the first data line measured
      with the new tare.

  Wiring
  ------
  HX711 : DOUT → D2,  SCK → D3,  VCC/GND → 3V3/GND
  DS18B20: DQ  → D4 (+4.7 kΩ to 3V3), VDD → 3V3, GND → GND

  Notes
  -----
  • Uses non‑blocking temperature polling: starts a new conversion every 1 s and
    reads the previous conversion on the next pass.
  • HX711 sampled each loop; delay(100) gives ≈10 Hz output stream.
  • Compensation coefficients (TC_OFFSET_KG, TC_SPAN_REL) are examples—tune to
    your own calibration data.
*/

#include "HX711.h"
#include <OneWire.h>
#include <DallasTemperature.h>

// ----------- user‑configurable constants ------------
const byte HX_DOUT_PIN = 2;
const byte HX_SCK_PIN = 3;
const byte ONEWIRE_PIN = 4;
const byte LED_PIN = 16; // curing LED pin

// Calibration (edit for your hardware)
const float CALIBRATION_FACTOR = 18.5f; // scale factor for grams
const float GRAMS_TO_NEWTONS = 0.00980665f; // standard gravity
const float TEMP_ZERO_PT = 25.0f;       // reference °C for compensation
const float TC_OFFSET_KG = 0.000f;      // kg zero drift / °C
const float TC_SPAN_REL = 0.0000f;      // relative span drift / °C

const unsigned long TEMP_INTERVAL_MS = 1000; // 1 s between temp polls
// -----------------------------------------------------

HX711 scale;
OneWire oneWire(ONEWIRE_PIN);
DallasTemperature ds18b20(&oneWire);

unsigned long nextTempPoll = 0; // scheduler for DS18B20
float temperatureC = NAN;       // last good temp value
float raw_g_old = 0;
bool tareAckPending = false; // set by tare command, cleared once ack is sent
void setup()
{
  Serial.begin(115200);
  while (!Serial)
  { /*wait for USB*/
  }

  // ---- DS18B20 init ----
  ds18b20.begin();
  ds18b20.setWaitForConversion(false); // non‑blocking mode
  nextTempPoll = millis();

  // ---- HX711 init ----
  scale.begin(HX_DOUT_PIN, HX_SCK_PIN);
  scale.set_scale(CALIBRATION_FACTOR);
  scale.tare();

  // -- Curing LED pin setup ----
  pinMode(LED_PIN, OUTPUT);
  analogWrite(LED_PIN, 0); // turn off curing LED

  // ---- Serial protocol ----
  Serial.setTimeout(5); // tiny timeout for readStringUntil
  // Serial.println(F("# temp_C,raw_force_N,comp_force_N"));
  // Serial.println(F("# send 'T' or 'tare' to zero"));
}

// ---------------------------------------------------------------------------
//  helper: handle commands from Raspberry Pi
// ---------------------------------------------------------------------------
void handleSerialCommands()
{
  if (!Serial.available())
    return;
  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toLowerCase();
  if (cmd == "t" || cmd == "tare")
  {
    scale.tare();
    tareAckPending = true; // ack is sent from loop() after the first post-tare reading
  }
  if (cmd.startsWith("start curing")) {
    
    int intensity = 100; // default
    int sep = cmd.lastIndexOf(' ');
    if (sep > 0 && sep + 1 < cmd.length()) {
      intensity = cmd.substring(sep + 1).toInt();
    }
    analogWrite(LED_PIN, map(intensity, 0, 100, 0, 255));
    Serial.println(F("# START_CURING"));
  }
  if (cmd == "stop curing")
  {
    analogWrite(LED_PIN, 0); // turn off curing LED
    Serial.println(F("# STOP_CURING"));
  }
}

// ---------------------------------------------------------------------------
//  helper: non‑blocking temperature polling
// ---------------------------------------------------------------------------
void pollTemperature()
{
  unsigned long now = millis();
  if (now >= nextTempPoll)
  {
    // start new conversion and grab the result of the previous one
    ds18b20.requestTemperatures();
    temperatureC = ds18b20.getTempCByIndex(0);
    nextTempPoll += TEMP_INTERVAL_MS;

    if(temperatureC == DEVICE_DISCONNECTED_C) {
      // sensor error
      ds18b20.begin(); // reinit bus
      ds18b20.requestTemperatures();
      temperatureC = ds18b20.getTempCByIndex(0);
    }
  }
}

void loop()
{
  handleSerialCommands();
  pollTemperature();

  // -------- Load‑cell reading --------
  float raw_g = scale.get_units(5); // grams
  if (tareAckPending)
    raw_g_old = raw_g; // don't average with a pre-tare value
  float raw_g_average = (raw_g + raw_g_old) / 2;
  // -------- Compensation (optional) ---
  float raw_kg = raw_g_average / 1000.0f;
  float zero_corr_kg = TC_OFFSET_KG * (temperatureC - TEMP_ZERO_PT);
  float span_corr = 1.0f + TC_SPAN_REL * (temperatureC - TEMP_ZERO_PT);
  float comp_kg = (raw_kg - zero_corr_kg) / span_corr;
  float raw_force_N = raw_g_average * GRAMS_TO_NEWTONS;
  float comp_force_N = comp_kg * 1000.0f * GRAMS_TO_NEWTONS;

  // -------- Output line ---------------
  Serial.print(temperatureC, 2);
  Serial.print(',');
  Serial.print(raw_force_N, 5);
  Serial.print(',');
  Serial.println(comp_force_N, 5);

  if (tareAckPending)
  {
    Serial.println(F("# TARE_OK"));
    tareAckPending = false;
  }

  raw_g_old = raw_g;
  // delay(100);   // ~10 Hz output (adjust if needed)
}
