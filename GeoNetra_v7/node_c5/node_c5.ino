// Select ESP32C5 Dev Module, UART0 and USB CDC on boot disabled.
// Update credentials in Node.cpp. Hardware definitions are in Hardware.h.
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include <Preferences.h>
void startNode();
void runNode();
void setup(){startNode();}
void loop(){runNode();}
