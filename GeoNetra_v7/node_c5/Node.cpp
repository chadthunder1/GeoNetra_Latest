#include <Arduino.h>
/* ================= 1. CONFIGURE THIS NODE ============================== */

#define NODE_ID        "N1"            // "N1", "N2", ... unique per node
#define NODE_CHAINAGE   8.0f           // metres from the portal. Used by the
                                       // ground station to place this node
                                       // on the drift axis. For a room demo
                                       // this is just where you stand it -
                                       // measure it and put the real number
                                       // here, because the dashboard shows
                                       // it and someone will ask.

/* --- downstream: the network THIS node offers (drone or next node joins) */
#define AP_SSID        "GEONETRA_N1"   // must match NODE_ID
#define AP_PASS "CHANGE_AP_PASS"
#define AP_CHANNEL     36              // 5 GHz: 36/40/44/48/149/153/157/161
                                       // Give adjacent hops DIFFERENT
                                       // channels or they halve each other.

/* --- upstream: what this node connects to (portal, router, or prev node) */
#define UP_SSID "CHANGE_UP_SSID"
#define UP_PASS "CHANGE_UP_PASS"

/* --- where telemetry ultimately goes.

   "0.0.0.0" means learn it from the first packet the ground station sends
   us. That is elegant and it fails on access points that drop broadcast
   between clients - which most phone hotspots do, and which cost us an
   evening. Put the Pi's real address here and the guessing stops.        */
#define GS_IP_STATIC   "192.168.50.4"  // <<<<<< the Pi, on the 5 GHz network

#define PORT_TELEM     9000            // upstream: node -> Pi
#define PORT_CMD       9001            // downstream: Pi -> node -> drone

/* ================= 2. RANGING CALIBRATION ==============================

   Log-distance path loss:        d = 10 ^ ( (P1m - RSSI) / (10 * n) )

   P1m  the RSSI you measure at exactly 1 metre. NOT a universal constant
        - it depends on this board's transmit power and antenna. Set it on
        the day with the CAL1M command.

   n    path loss exponent. 2.0 is free space. A straight tunnel behaves as
        a waveguide and can be LOWER than 2 (1.6-1.8). A cluttered indoor
        space is 2.7-3.5. Set it with the SETN command once you have two
        known distances.
   ======================================================================= */

#define DEFAULT_P1M    -45.0f          // dBm at 1 m, 5 GHz, typical C5
#define DEFAULT_N       2.2f
#define RSSI_EMA_ALPHA  0.25f          // smoothing on the raw RSSI
#define MAX_STATIONS    4

/* ================= 3. STORE AND FORWARD =============================== */

#define BUFFER_SLOTS    120            // datagrams held when uplink is down
#define BUFFER_SLOT_LEN 1280            // bytes each  (~150 KiB of RAM)
#define UPLINK_DEAD_MS  4000           // no upstream for this long = buffer

/* ---- PIN MAP — nothing is required. Set to a real pin if fitted. ------ */
#define PIN_LED        -1
#define PIN_BUZZ       -1

#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_wifi.h>
#include <math.h>
#include "Hardware.h"
#define WALL_TRANSMITTER
#include "Recovery.h"

/* ================= STATE =============================================== */

WiFiUDP udpDown;      // AP side  : receives from drone / downstream node
WiFiUDP udpUp;        // STA side : sends to the ground station
WiFiUDP udpCmd;       // receives commands from upstream

IPAddress gsIp;
bool      gsKnown = false;

float p1m = DEFAULT_P1M;
float pathN = DEFAULT_N;

struct Peer {
  uint8_t  mac[6];
  bool     used = false;
  float    rssiEma = 0;
  float    rssiVar = 9.0f;        // dB^2, seeds at 3 dB sigma
  float    dist = 0, distErr = 0;
  uint32_t lastSeen = 0;
  IPAddress ip;                    // learned when it sends us a datagram
  char     label[12] = "";         // drone id from its JSON, if we see one
};
Peer peers[MAX_STATIONS];

static uint8_t  ring[BUFFER_SLOTS][BUFFER_SLOT_LEN];
static uint16_t ringLen[BUFFER_SLOTS];
static int      ringHead = 0, ringCount = 0;

uint32_t fwdUp = 0, fwdDown = 0, dropped = 0, buffered = 0, flushed = 0;
uint32_t lastUpstreamOk = 0;
uint32_t pingSentUs = 0, lastRttUs = 0;
bool     pingPending = false;

/* ================= HELPERS ============================================= */

uint8_t currentChannel(){
  uint8_t pri=0; wifi_second_chan_t sec;
  esp_wifi_get_channel(&pri, &sec);
  return pri;
}
const char *bandName(){ return currentChannel() >= 15 ? "5GHz" : "2.4GHz"; }

bool upstreamUp(){ return WiFi.status() == WL_CONNECTED; }

/* d = 10^((P1m - RSSI)/(10n))
   The error bar is not decoration. Differentiating the model:
       dd/dRSSI = d * ln(10) / (10n)
   so a 3 dB RSSI standard deviation at n=2.2 is about 30 % of the range,
   whatever the range. Report that, and never quote a bare number. */
void rssiToDistance(float rssi, float rssiSigma, float *d, float *err){
  *d = powf(10.0f, (p1m - rssi) / (10.0f * pathN));
  *err = *d * logf(10.0f) / (10.0f * pathN) * rssiSigma;
}

Peer *findPeer(const uint8_t *mac){
  for (int i = 0; i < MAX_STATIONS; i++)
    if (peers[i].used && !memcmp(peers[i].mac, mac, 6)) return &peers[i];
  return nullptr;
}

Peer *addPeer(const uint8_t *mac, int8_t rssi){
  for (int i = 0; i < MAX_STATIONS; i++){
    if (!peers[i].used){
      peers[i].used = true;
      memcpy(peers[i].mac, mac, 6);
      peers[i].rssiEma = rssi;
      peers[i].rssiVar = 9.0f;
      peers[i].lastSeen = millis();
      return &peers[i];
    }
  }
  return nullptr;
}

/* Read RSSI for every station associated to our AP. This is the
   measurement - the drone must be joined to THIS node for it to exist. */
void pollStations(){
  wifi_sta_list_t list;
  if (esp_wifi_ap_get_sta_list(&list) != ESP_OK) return;

  for (int i = 0; i < list.num && i < MAX_STATIONS; i++){
    int8_t r = list.sta[i].rssi;
    Peer *p = findPeer(list.sta[i].mac);
    if (!p) p = addPeer(list.sta[i].mac, r);
    if (!p) continue;

    float prev = p->rssiEma;
    p->rssiEma = RSSI_EMA_ALPHA * r + (1 - RSSI_EMA_ALPHA) * prev;
    float dev  = r - p->rssiEma;
    p->rssiVar = 0.9f * p->rssiVar + 0.1f * dev * dev;
    p->lastSeen = millis();

    rssiToDistance(p->rssiEma, sqrtf(p->rssiVar), &p->dist, &p->distErr);
  }

  // forget anything that has not been seen for 10 s
  for (int i = 0; i < MAX_STATIONS; i++)
    if (peers[i].used && millis() - peers[i].lastSeen > 10000)
      peers[i].used = false;
}

/* ================= STORE AND FORWARD ================================== */

void bufferPush(const uint8_t *d, uint16_t n){
  if (n > BUFFER_SLOT_LEN) n = BUFFER_SLOT_LEN;
  int slot = (ringHead + ringCount) % BUFFER_SLOTS;
  if (ringCount == BUFFER_SLOTS){            // full: drop the OLDEST
    ringHead = (ringHead + 1) % BUFFER_SLOTS;
    dropped++;
  } else ringCount++;
  memcpy(ring[slot], d, n);
  ringLen[slot] = n;
  buffered++;
}

bool sendUpstream(const uint8_t *d, uint16_t n){
  if (!upstreamUp() || !gsKnown) return false;
  if (!udpUp.beginPacket(gsIp, PORT_TELEM)) return false;
  udpUp.write(d, n);
  if (!udpUp.endPacket()) return false;
  fwdUp++;
  lastUpstreamOk = millis();
  return true;
}

/* Drain the backlog gently - a burst of 120 datagrams at once just gets
   dropped by the next hop's receive queue. */
void bufferFlush(){
  static uint32_t drainAt=0; if(millis()-drainAt<40)return; drainAt=millis();
  int budget = 4;
  while (ringCount && budget--){
    if (!sendUpstream(ring[ringHead], ringLen[ringHead])) return;
    ringHead = (ringHead + 1) % BUFFER_SLOTS;
    ringCount--;
    flushed++;
  }
}

/* ================= MESSAGES =========================================== */

void sendNodeReport(){
  char j[BUFFER_SLOT_LEN];
  char position[32]="null";
  if(hw::valid)snprintf(position,sizeof position,"%.2f",hw::chain);
  int o = 0;

  o += snprintf(j + o, sizeof(j) - o,
    "{\"t\":\"node\",\"id\":\"%s\",\"chain\":%s,\"ap\":\"%s\",\"ch\":%d,"
    "\"band\":\"%s\",\"up\":%d,\"upRssi\":%d,\"ip\":\"%s\","
    "\"p1m\":%.1f,\"n\":%.2f,"
    "\"fwdUp\":%lu,\"fwdDn\":%lu,\"buf\":%d,\"bufMax\":%d,"
    "\"stored\":%lu,\"flushed\":%lu,\"drop\":%lu,"
    "\"rttUs\":%lu,\"cDistKm\":%.1f,\"peers\":[",
    NODE_ID, position, AP_SSID, currentChannel(), bandName(),
    upstreamUp() ? 1 : 0, upstreamUp() ? (int)WiFi.RSSI() : 0,
    upstreamUp() ? WiFi.localIP().toString().c_str() : "0.0.0.0",
    p1m, pathN,
    (unsigned long)fwdUp, (unsigned long)fwdDown, ringCount, BUFFER_SLOTS,
    (unsigned long)buffered, (unsigned long)flushed, (unsigned long)dropped,
    (unsigned long)lastRttUs, (299.792458f * lastRttUs) / 2000.0f);

  bool first = true;
  for (int i = 0; i < MAX_STATIONS; i++){
    if (!hw::valid || !peers[i].used) continue;
    o += snprintf(j + o, sizeof(j) - o,
      "%s{\"mac\":\"%02X%02X%02X\",\"who\":\"%s\",\"rssi\":%.1f,"
      "\"d\":%.2f,\"err\":%.2f}",
      first ? "" : ",",
      peers[i].mac[3], peers[i].mac[4], peers[i].mac[5],
      peers[i].label, peers[i].rssiEma, peers[i].dist, peers[i].distErr);
    first = false;
  }
  if(o<0||size_t(o)>=sizeof j){dropped++;return;}
  int k=snprintf(j+o,sizeof(j)-o,
    "],\"a2\":{\"anchor\":%d,\"epoch\":%u,\"boot\":%u,\"ms\":%u,"
    "\"trip\":%d,\"imu\":%d,\"fram\":%d,\"seq\":%u,\"post\":%u,"
    "\"vin_mV\":%u,\"eco\":%d,\"ch4_adc_mV\":%u,\"co_adc_mV\":%u,"
    "\"vent\":%u,\"ratio\":%.3f,\"base\":%.3f}}",
    hw::valid,hw::epoch,hw::boot,unsigned(millis()),hw::tripped,hw::imu,hw::memory,
    hw::seq,hw::post,hw::vin,hw::low,hw::ch4,hw::co,hw::vent,hw::ratio,hw::baseline);
  if(k<0||size_t(k)>=sizeof(j)-o){dropped++;return;}
  // A delayed anchor report must never look like a current position fix.
  // A2 measurement history stays on FRAM; live status is regenerated.
  sendUpstream((const uint8_t*)j, strlen(j));
}

void sendPing(){
  if (!upstreamUp() || !gsKnown) return;
  pingSentUs = micros();
  pingPending = true;
  char j[96];
  snprintf(j, sizeof(j), "{\"t\":\"ping\",\"id\":\"%s\",\"us\":%lu}",
           NODE_ID, (unsigned long)pingSentUs);
  sendUpstream((const uint8_t*)j, strlen(j));
}

void sendEvt(const char *kind, const char *msg, int sev){
  char j[220];
  snprintf(j, sizeof(j),
    "{\"t\":\"evt\",\"id\":\"%s\",\"kind\":\"%s\",\"sev\":%d,\"msg\":\"%s\"}",
    NODE_ID, kind, sev, msg);
  if (!sendUpstream((const uint8_t*)j, strlen(j)))
    bufferPush((const uint8_t*)j, strlen(j));
}

/* ================= COMMANDS =========================================== */

void handleCommand(char *c){
  // Commands addressed to this node are consumed. Everything else is
  // relayed downstream, so one dashboard reaches the whole chain.
  char *colon = strchr(c, ':');
  bool mine = false;
  if (colon){
    *colon = 0;
    mine = !strcmp(c, NODE_ID) || !strcmp(c, "ALL") || !strcmp(c, "NODE");
    if (!mine){ *colon = ':'; }          // not ours - restore and relay
    else c = colon + 1;
  }
  if (!mine) return;                      // relayed by the caller

  Serial.printf("[cmd] %s\n", c);

  if (!strcmp(c,"VENTTEST")){hw::test(false);}
  else if (!strncmp(c, "CAL1M", 5)){
    /* Put the drone at EXACTLY 1 m from this node, then send CAL1M.
       Whatever RSSI we see now becomes the reference. Everything
       downstream is a ratio to it, so doing this badly poisons every
       distance the node will ever report. */
    float best = -127; bool any = false;
    for (int i = 0; i < MAX_STATIONS; i++)
      if (peers[i].used && peers[i].rssiEma > best){ best = peers[i].rssiEma; any = true; }
    if (any){
      p1m = best;
      char m[80]; snprintf(m, sizeof(m), "P1m set to %.1f dBm", p1m);
      Serial.println(m);
      sendEvt("CAL1M", m, 0);
    } else sendEvt("CAL1M", "no station associated - nothing to calibrate", 1);
  }
  else if (!strncmp(c, "SETN", 4)){
    float v = atof(c + 4);
    if (v > 1.0f && v < 5.0f){
      pathN = v;
      char m[60]; snprintf(m, sizeof(m), "path loss exponent n = %.2f", pathN);
      sendEvt("SETN", m, 0);
    } else sendEvt("SETN", "n must be between 1.0 and 5.0", 1);
  }
  else if (!strcmp(c, "FLUSH")){ bufferFlush(); sendEvt("FLUSH", "buffer drain requested", 0); }
  else if (!strcmp(c, "CLEARBUF")){ ringHead = ringCount = 0; sendEvt("CLEARBUF", "buffer cleared", 0); }
  else if (!strcmp(c, "STATUS")){ sendNodeReport(); }
}

/* ================= SETUP ============================================== */

void startNode(){
  Serial.begin(115200);
  hw::begin();
  Serial.printf("\n=== GeoNetra mesh node %s  (chainage %.1f m) ===\n",
                NODE_ID, hw::chain);

  if (PIN_LED  >= 0) pinMode(PIN_LED, OUTPUT);
  if (PIN_BUZZ >= 0) pinMode(PIN_BUZZ, OUTPUT);

  /* Force 5 GHz on BOTH interfaces. Without this the C5 will happily bring
     the AP up on 2.4 GHz and everything still "works" - on the band the
     flight controllers and every phone in the room already occupy. */
  WiFi.mode(WIFI_AP_STA);
#if SOC_WIFI_SUPPORT_5G
  if(esp_wifi_set_band_mode(WIFI_BAND_MODE_5G_ONLY)!=ESP_OK) Serial.println("Band setup failed");
#else
  #warning "This core does not expose 5 GHz band mode. Update to Arduino-ESP32 3.3.0+."
#endif



  // downstream first, so the drone has something to join immediately
  if(!strcmp(AP_PASS,"CHANGE_AP_PASS")||!strcmp(UP_PASS,"CHANGE_UP_PASS")){
    WiFi.mode(WIFI_OFF);Serial.println("Edit Node.cpp credentials. Offline hardware mode.");
    for(;;){hw::tick();delay(2);}
  }
  bool apOk = WiFi.softAP(AP_SSID, AP_PASS, AP_CHANNEL, 0, MAX_STATIONS);
  delay(400);
  Serial.printf("[ap ] %s %s  ch %d  band %s  ip %s\n",
                AP_SSID, apOk ? "up" : "FAILED", currentChannel(), bandName(),
                WiFi.softAPIP().toString().c_str());

  // upstream
  WiFi.begin(UP_SSID, UP_PASS);
  Serial.printf("[sta] joining %s", UP_SSID);
  uint32_t t0 = millis();
  while (!upstreamUp() && millis() - t0 < 20000){ hw::tick(); delay(5); }
  Serial.println();
  if (upstreamUp()){
    Serial.printf("[sta] joined  rssi %d  ip %s\n",
                  WiFi.RSSI(), WiFi.localIP().toString().c_str());
    lastUpstreamOk = millis();
  } else {
    Serial.println("[sta] NO UPSTREAM - buffering from the start");
  }

  if (currentChannel() < 15){
    Serial.println(F("*** WARNING: channel below 15 = 2.4 GHz, not 5 GHz."));
  }

  /* AP and STA share one radio, so they share one channel. If the upstream
     network is on a different channel the AP is dragged to it and your
     careful channel plan evaporates. Print it so you find out now. */
  Serial.printf("[rf ] operating channel is %d - adjacent hops should differ\n",
                currentChannel());

  IPAddress fixed;
  if (fixed.fromString(GS_IP_STATIC) && fixed != IPAddress(0,0,0,0)){
    gsIp = fixed; gsKnown = true;
    Serial.printf("[gs ] static ground station %s\n", gsIp.toString().c_str());
  }

  ferry::begin();
  udpDown.begin(PORT_TELEM);          // downstream telemetry arrives here
  udpCmd.begin(PORT_CMD);             // commands from upstream arrive here
  udpUp.begin(PORT_TELEM + 300);      // our own transmit socket

  Serial.printf("[udp] in %d (telemetry) / %d (commands)\n", PORT_TELEM, PORT_CMD);
  Serial.println(F("[cmd] N1:CAL1M  N1:SETN 2.2  N1:FLUSH  N1:CLEARBUF  N1:STATUS"));
}

/* ================= LOOP =============================================== */

void runNode(){
  ferry::tick(upstreamUp());
  hw::tick();
  static uint32_t tReport = 0, tPoll = 0, tPing = 0, tLed = 0, tRetry = 0;
  uint32_t now = millis();

  /* ---- downstream in: relay it upstream, or buffer it ---- */
  int sz = udpDown.parsePacket();
  if (sz > 0){
    static uint8_t buf[BUFFER_SLOT_LEN + 1];
    int n = udpDown.read(buf, BUFFER_SLOT_LEN);
    if(sz>BUFFER_SLOT_LEN){dropped++;return;}
    if (n > 0){
      buf[n] = 0;
      IPAddress from = udpDown.remoteIP();

      /* Learn which peer this IP belongs to, so the ranging table can be
         labelled with the aircraft's own id instead of a MAC fragment. */
      const char *idp = strstr((char*)buf, "\"id\":\"");
      if (idp){
        char who[12] = {0};
        sscanf(idp + 6, "%11[^\"]", who);
        for (int i = 0; i < MAX_STATIONS; i++)
          if (peers[i].used && (peers[i].ip == from || peers[i].label[0] == 0)){
            peers[i].ip = from;
            for(char &c:who)if(c && !isalnum((unsigned char)c) && c!=45 && c!=95)c=95;
            strncpy(peers[i].label, who, sizeof(peers[i].label) - 1);
            break;
          }
      }

      if (!sendUpstream(buf,n)){
        // Expired geometry, live positions and gas readings cannot be replayed as live.
        char archive[BUFFER_SLOT_LEN];
        int len=snprintf(archive,sizeof archive,
          R"({"t":"history","id":"%s","record":{"rx":%u,"epoch":%u,"valid":%d,"chain":%.2f,"packet":%s}})",
          NODE_ID,unsigned(millis()),unsigned(hw::epoch),hw::valid,hw::chain,(char*)buf);
        if(buf[0]=='{' && len>0 && len<BUFFER_SLOT_LEN)bufferPush((const uint8_t*)archive,len);
        else dropped++;
      }
    }
  }

  /* ---- upstream in: commands, pongs ---- */
  sz = udpCmd.parsePacket();
  if (sz > 0){
    char cbuf[200];
    int n = udpCmd.read((uint8_t*)cbuf, sizeof(cbuf) - 1);
    if (n > 0){
      cbuf[n] = 0;
      if(gsKnown && gsIp!=udpCmd.remoteIP())return;
      if (!gsKnown){
        gsIp = udpCmd.remoteIP(); gsKnown = true;
        Serial.printf("[gs ] ground station at %s\n", gsIp.toString().c_str());
      }
      lastUpstreamOk = now;

      if (!strncmp(cbuf, "PONG", 4)){
        if(pingPending && uint32_t(strtoul(cbuf+4,nullptr,10))==pingSentUs)ferry::pong=millis();
        if (pingPending){ lastRttUs = micros() - pingSentUs; pingPending = false; }
      } else if (!strncmp(cbuf, "HELLO", 5)){
        Serial.println(F("[gs ] hello"));
      } else {
        char copy[200];
        strncpy(copy, cbuf, sizeof(copy) - 1); copy[sizeof(copy)-1] = 0;
        handleCommand(copy);

        /* Relay every command downstream regardless - the drone and any
           further node are behind us and this is their only path. */
        for (int i = 0; i < MAX_STATIONS; i++){
          if (!peers[i].used || peers[i].ip == IPAddress(0,0,0,0)) continue;
          udpUp.beginPacket(peers[i].ip, PORT_CMD);
          udpUp.write((const uint8_t*)cbuf, n);
          if (udpUp.endPacket()) fwdDown++;
        }
        /* Also hit the AP subnet broadcast, so a station that has not sent
           us anything yet still receives commands. */
        IPAddress bc = WiFi.softAPIP(); bc[3] = 255;
        udpUp.beginPacket(bc, PORT_CMD);
        udpUp.write((const uint8_t*)cbuf, n);
        udpUp.endPacket();
      }
    }
  }

  /* ---- periodic ---- */
  if (now - tPoll   >= 250) { tPoll = now;   pollStations(); }
  if (now - tPing   >= (hw::low?5000:500)) { tPing = now;   sendPing(); }
  if (now - tReport >= (hw::low?5000:1000)){ tReport = now; sendNodeReport(); }

  if (ringCount && upstreamUp() && gsKnown) bufferFlush();

  /* ---- upstream watchdog ---- */
  if (!upstreamUp() && now - tRetry > (hw::low?30000:8000)){
    tRetry = now;
    Serial.println(F("[sta] upstream down, reconnecting"));
    WiFi.reconnect();
  }

  /* ---- LED: slow = healthy, fast = buffering, solid = no upstream ---- */
  if (PIN_LED >= 0){
    if (!upstreamUp())      digitalWrite(PIN_LED, HIGH);
    else {
      uint32_t period = ringCount ? 150 : 900;
      if (now - tLed >= period){ tLed = now; digitalWrite(PIN_LED, !digitalRead(PIN_LED)); }
    }
  }
  
}
