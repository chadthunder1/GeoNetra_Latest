/* GeoNetra v7 • leader camera. Use AI Thinker ESP32-CAM.
   MJPEG on the 2.4 GHz side of the same isolated LAN as the Pi.
   Independent of the Kakute and C5. No flight authority. */
#define MODE_STA     1     // join an existing 2.4 GHz network (normal)
#define MODE_SOFTAP  2     // be its own network (fallback, see README)

#define CAM_MODE   MODE_STA        // <<<<<<

/* Must be the SAME network the Pi and the C5 links are on, or the
   dashboard cannot reach the camera's stream. The ESP32-CAM is 2.4 GHz
   only, so that network has to have a 2.4 GHz side. */
#define STA_SSID "SET_24GHZ_SSID"
#define STA_PASS "SET_PASSWORD"

#define AP_SSID    "GEONETRA_CAM"  // used only in MODE_SOFTAP
#define AP_PASS "SET_PASSWORD"

#define GS_PORT    9000            // ground station telemetry port

/* Ground station address.

   Leave this "" and the camera announces itself by UDP broadcast to the
   subnet. That works on a router. It very often does NOT work on a phone
   hotspot: many of them forward unicast between clients happily - which is
   why SSH works - while silently dropping broadcast and multicast. The
   symptom is a camera that is plainly on the network and completely
   invisible to the dashboard.

   Put the Pi's address here and the guessing stops. */
#define GS_IP      "192.168.50.4"   // "" = discover by broadcast
#define STREAM_PORT 81

#define FRAME_SIZE   FRAMESIZE_QVGA   // 320x240. QVGA is the right trade here.
#define JPEG_QUALITY 12               // lower number = better = bigger

#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_camera.h>
#include <esp_http_server.h>
#include <esp_timer.h>

/* ---- AI Thinker ESP32-CAM pin map (do not change unless your board differs) */
#define PWDN_GPIO   32
#define RESET_GPIO  -1
#define XCLK_GPIO    0
#define SIOD_GPIO   26
#define SIOC_GPIO   27
#define Y9_GPIO     35
#define Y8_GPIO     34
#define Y7_GPIO     39
#define Y6_GPIO     36
#define Y5_GPIO     21
#define Y4_GPIO     19
#define Y3_GPIO     18
#define Y2_GPIO      5
#define VSYNC_GPIO  25
#define HREF_GPIO   23
#define PCLK_GPIO   22
#define FLASH_GPIO   4          // the very bright white LED. Leave it off.

httpd_handle_t stream_httpd = NULL;
WiFiUDP udp;

uint32_t frameCount = 0;
uint32_t lastFrameBytes = 0;
uint8_t  viewers = 0;

static const char *STREAM_CT  = "multipart/x-mixed-replace;boundary=gnframe";
static const char *STREAM_BND = "\r\n--gnframe\r\n";
static const char *STREAM_HDR = "Content-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n";

/* ================= MJPEG handler ======================================= */

static esp_err_t stream_handler(httpd_req_t *req){
  camera_fb_t *fb = NULL;
  char part[80];
  esp_err_t res = httpd_resp_set_type(req, STREAM_CT);
  if (res != ESP_OK) return res;
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");

  viewers++;
  while (true){
    fb = esp_camera_fb_get();
    if (!fb){ res = ESP_FAIL; break; }

    size_t hlen = snprintf(part, sizeof(part), STREAM_HDR, fb->len);
    if (httpd_resp_send_chunk(req, STREAM_BND, strlen(STREAM_BND)) != ESP_OK ||
        httpd_resp_send_chunk(req, part, hlen) != ESP_OK ||
        httpd_resp_send_chunk(req, (const char*)fb->buf, fb->len) != ESP_OK){
      esp_camera_fb_return(fb);
      res = ESP_FAIL;
      break;
    }
    lastFrameBytes = fb->len;
    frameCount++;
    esp_camera_fb_return(fb);
  }
  if (viewers) viewers--;
  return res;
}

static esp_err_t still_handler(httpd_req_t *req){
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) return httpd_resp_send_500(req);
  httpd_resp_set_type(req, "image/jpeg");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  esp_err_t r = httpd_resp_send(req, (const char*)fb->buf, fb->len);
  lastFrameBytes = fb->len;
  frameCount++;
  esp_camera_fb_return(fb);
  return r;
}

void startStreamServer(){
  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
  cfg.server_port = STREAM_PORT;
  cfg.ctrl_port   = STREAM_PORT + 100;
  cfg.max_uri_handlers = 4;

  httpd_uri_t stream = { "/stream", HTTP_GET, stream_handler, NULL };
  httpd_uri_t still  = { "/still",  HTTP_GET, still_handler,  NULL };

  if (httpd_start(&stream_httpd, &cfg) == ESP_OK){
    httpd_register_uri_handler(stream_httpd, &stream);
    httpd_register_uri_handler(stream_httpd, &still);
    Serial.printf("[http] streaming on :%d/stream  (single frame: /still)\n", STREAM_PORT);
  } else {
    Serial.println(F("[http] FAILED to start"));
  }
}

/* ================= camera init ========================================= */

bool cameraBegin(){
  camera_config_t c;
  c.ledc_channel = LEDC_CHANNEL_0;
  c.ledc_timer   = LEDC_TIMER_0;
  c.pin_d0=Y2_GPIO;  c.pin_d1=Y3_GPIO;  c.pin_d2=Y4_GPIO;  c.pin_d3=Y5_GPIO;
  c.pin_d4=Y6_GPIO;  c.pin_d5=Y7_GPIO;  c.pin_d6=Y8_GPIO;  c.pin_d7=Y9_GPIO;
  c.pin_xclk=XCLK_GPIO;   c.pin_pclk=PCLK_GPIO;
  c.pin_vsync=VSYNC_GPIO; c.pin_href=HREF_GPIO;
  c.pin_sccb_sda=SIOD_GPIO; c.pin_sccb_scl=SIOC_GPIO;
  c.pin_pwdn=PWDN_GPIO;   c.pin_reset=RESET_GPIO;
  c.xclk_freq_hz = 20000000;
  c.pixel_format = PIXFORMAT_JPEG;
  c.frame_size   = FRAME_SIZE;
  c.jpeg_quality = JPEG_QUALITY;
  c.grab_mode    = CAMERA_GRAB_LATEST;   // always the newest frame, never a queue
  c.fb_location  = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
  c.fb_count     = psramFound() ? 2 : 1;

  esp_err_t err = esp_camera_init(&c);
  if (err != ESP_OK){
    Serial.printf("[cam] init failed 0x%x - check the ribbon seat and the 5 V rail\n", err);
    return false;
  }
  sensor_t *s = esp_camera_sensor_get();
  s->set_vflip(s, 0);        // set to 1 if the camera is mounted upside down
  s->set_hmirror(s, 0);
  s->set_brightness(s, 1);   // a touch up: mine and tunnel interiors are dark
  Serial.printf("[cam] ok  %s  QVGA q%d\n", psramFound()?"PSRAM":"DRAM only", JPEG_QUALITY);
  return true;
}

/* ================= heartbeat to the ground station ===================== */

IPAddress gsIp;
bool gsKnown = false;

void sendCamStat(){
  IPAddress ip =
#if CAM_MODE == MODE_STA
    WiFi.localIP();
#else
    WiFi.softAPIP();
#endif

  IPAddress dst;
  if (strlen(GS_IP) && dst.fromString(GS_IP)){
    /* explicit address - no broadcast, nothing to be dropped */
  } else if (gsKnown) {
    dst = gsIp;
  } else {
    IPAddress mask =
#if CAM_MODE == MODE_STA
      WiFi.subnetMask();
#else
      IPAddress(255,255,255,0);
#endif
    for (int i=0;i<4;i++) dst[i] = ip[i] | (~mask[i] & 0xFF);
  }

  char j[300];
  snprintf(j,sizeof(j),
    "{\"t\":\"cam\",\"id\":\"lidar\",\"ok\":1,\"ip\":\"%s\",\"port\":%d,"
    "\"url\":\"http://%s:%d/stream\",\"still\":\"http://%s:%d/still\","
    "\"frames\":%lu,\"bytes\":%lu,\"viewers\":%d,\"rssi\":%d,\"band\":\"2.4GHz\"}",
    ip.toString().c_str(), STREAM_PORT,
    ip.toString().c_str(), STREAM_PORT,
    ip.toString().c_str(), STREAM_PORT,
    (unsigned long)frameCount, (unsigned long)lastFrameBytes, viewers,
#if CAM_MODE == MODE_STA
    (int)WiFi.RSSI()
#else
    0
#endif
  );
  udp.beginPacket(dst, GS_PORT);
  udp.write((const uint8_t*)j, strlen(j));
  udp.endPacket();
}

/* ================= setup / loop ======================================== */

void setup(){
  Serial.begin(115200);
  delay(400);
  Serial.println(F("\n=== GeoNetra camera - ESP32-CAM - 2.4 GHz ==="));

  pinMode(FLASH_GPIO, OUTPUT);
  digitalWrite(FLASH_GPIO, LOW);      // the flash LED stays OFF

  if (!cameraBegin()){
    Serial.println(F("[cam] halting"));
    while (true) delay(1000);
  }

#if CAM_MODE == MODE_STA
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);               // sleep adds hundreds of ms of jitter
  WiFi.setAutoReconnect(true);        // let the stack retry on its own too
  WiFi.persistent(true);
  WiFi.begin(STA_SSID, STA_PASS);
  Serial.printf("[wifi] joining %s", STA_SSID);
  uint32_t t0 = millis();
  while (WiFi.status()!=WL_CONNECTED && millis()-t0 < 25000){ delay(300); Serial.print("."); }
  Serial.println();
  if (WiFi.status()==WL_CONNECTED)
    Serial.printf("[wifi] joined  ip %s  rssi %d\n",
                  WiFi.localIP().toString().c_str(), WiFi.RSSI());
  else
    Serial.println(F("[wifi] NOT CONNECTED - is GEONETRA_24 up, and is it 2.4 GHz?"));
#else
  WiFi.mode(WIFI_AP);
  WiFi.softAP(AP_SSID, AP_PASS, 6, 0, 4);
  Serial.printf("[wifi] SoftAP %s  ip %s\n", AP_SSID, WiFi.softAPIP().toString().c_str());
  Serial.println(F("[wifi] join this network and open http://192.168.4.1:81/stream"));
#endif

  udp.begin(GS_PORT + 200);
  startStreamServer();
}

void loop(){
  static uint32_t tStat = 0;
  uint32_t now = millis();

  if (now - tStat >= 1000){ tStat = now; sendCamStat(); }

#if CAM_MODE == MODE_STA
  /* Staying on the network matters more than anything else this board does.
     Three escalating steps, because each fixes a different failure:

       reconnect()          - the association dropped, the AP is still there
       disconnect+begin()   - the AP went away and came back; reconnect()
                              alone often will not re-associate after that
       restart()            - something is wedged. A reboot takes 4 seconds
                              and is far better than a dead panel. */
  static uint32_t tRetry = 0, downSince = 0;
  static uint8_t  tries = 0;

  if (WiFi.status() == WL_CONNECTED){
    downSince = 0; tries = 0;
  } else {
    if (!downSince){
      downSince = now;
      Serial.println(F("[wifi] link lost"));
    }
    if (now - tRetry > 5000){
      tRetry = now;
      tries++;
      if (tries <= 3){
        Serial.printf("[wifi] reconnect %u\n", tries);
        WiFi.reconnect();
      } else if (tries <= 8){
        Serial.printf("[wifi] full rejoin %u\n", tries);
        WiFi.disconnect(true);
        delay(120);
        WiFi.begin(STA_SSID, STA_PASS);
      }
    }
    if (now - downSince > 60000){
      Serial.println(F("[wifi] down 60 s - restarting"));
      delay(80);
      ESP.restart();
    }
  }

  /* Signal strength once a second, so a marginal link is visible in the
     serial log BEFORE it becomes a dropout in front of an audience. */
  static uint32_t tRssi = 0;
  if (WiFi.status()==WL_CONNECTED && now - tRssi > 5000){
    tRssi = now;
    int r = WiFi.RSSI();
    Serial.printf("[wifi] rssi %d dBm%s\n", r,
                  r < -75 ? "  <-- WEAK, move closer" : "");
  }
#endif

  delay(20);
}
