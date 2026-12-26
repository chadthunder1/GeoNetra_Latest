#include <bits/stdc++.h>
#include <math.h>
using std::max;using std::min;
#define CONFIG_IDF_TARGET_ESP32C5 1
#define SERIAL_8N1 0
#define WIFI_BAND_MODE_5G_ONLY 1
#define WIFI_STA 1
#define ESP_OK 0
#define WL_CONNECTED 1
#define RAD_TO_DEG 57.2957795
#define MBEDTLS_MD_SHA256 6
#define MAV_CMD_SET_MESSAGE_INTERVAL 511
#define MAVLINK_MAX_PACKET_LEN 280
#define MAVLINK_COMM_0 0
#define MAVLINK_MSG_ID_HEARTBEAT 0
#define MAVLINK_MSG_ID_LOCAL_POSITION_NED 32
#define MAVLINK_MSG_ID_ATTITUDE 30
#define MAVLINK_MSG_ID_DISTANCE_SENSOR 132
#define MAVLINK_MSG_ID_EKF_STATUS_REPORT 193
#define MAV_SENSOR_ROTATION_PITCH_270 25
#define MAV_FRAME_LOCAL_NED 1
unsigned tick=200;
uint32_t millis(){return tick;}
struct HardwareSerial{HardwareSerial(int){} void setRxBufferSize(int){} void begin(int,int,int,int){} int available(){return 0;} int read(){return 0;}void write(uint8_t*,int){} }Serial0(0);
struct IPAddress{int ip=0;bool operator==(IPAddress a){return ip==a.ip;} bool operator!=(IPAddress a){return ip!=a.ip;} void fromString(const char*){}};
struct WiFiUDP{std::string data;IPAddress remote;int parsePacket(){return data.size();}
 int read(uint8_t *b,size_t n){n=min(n,data.size());memcpy(b,data.data(),n);data.clear();return n;}
 IPAddress remoteIP(){return remote;}void beginPacket(IPAddress,int){}template<class T>void print(T){}void endPacket(){}void begin(int){}void stop(){}};
struct {int status(){return 0;}int channel(){return 36;}int RSSI(){return -45;}void mode(int){}void setAutoReconnect(bool){}void begin(const char*,const char*){}} WiFi;
struct mavlink_message_t{int sysid,compid,msgid;}; struct mavlink_status_t{};
struct mavlink_local_position_ned_t{float x,y,z,vx,vy,vz;};
struct mavlink_attitude_t{float yaw,roll,pitch;};
struct mavlink_distance_sensor_t{int current_distance,orientation,min_distance,max_distance,signal_quality;};
#define STUB(fn) template<class... T>int fn(T...){return 0;}
STUB(mavlink_msg_to_send_buffer) STUB(mavlink_msg_command_long_pack) STUB(mavlink_parse_char)
STUB(mavlink_msg_heartbeat_get_custom_mode) STUB(mavlink_msg_heartbeat_get_base_mode)
STUB(mavlink_msg_local_position_ned_decode) STUB(mavlink_msg_attitude_decode) STUB(mavlink_msg_distance_sensor_decode)
STUB(mavlink_msg_ekf_status_report_get_flags) STUB(esp_wifi_set_band_mode) STUB(esp_random) STUB(analogReadMilliVolts)
int sent;float sentX;
void mavlink_msg_set_position_target_local_ned_pack(int,int,mavlink_message_t*,int,int,int,int,int mask,float x,float,float,float,float,float,float,float,float,float,float){assert(mask==0xdf8);sentX=x;sent++;}
const int* mbedtls_md_info_from_type(int){static int i;return &i;}
int mbedtls_md_hmac(const int*,const uint8_t*,size_t,const uint8_t*,size_t,uint8_t*d){memset(d,0,32);return 0;}
#include "../../drone_link_c5/Recovery.h"
#include "companion.inc"
int main(){
 armed=ekf=outputEnabled=true;mode=4;agl=1;front=3;
 heartbeatAt=posAt=attAt=ekfAt=rangeAt=scanAt=peerAt=190;
 peerPose=true;peerX=LEADER?-2:2;other.ip=1;
 auto deliver=[](std::string cmd){control.data=std::string(64,'0')+" "+role+" 0 "+cmd;receive();};
 deliver("191 0 0 0 0");assert(holding&&sent==1);
 deliver("192 1 0.16 0 -1");assert(!tracking);
 deliver("193 0 0 0 0");deliver("194 1 0.16 0 0");assert(tracking&&sentX>.15);
 nx=.12;deliver("195 0 0 0 0");assert(holding&&!tracking&&sentX==nx);
 nx=.17;deliver("196 0 0 0 0");assert(sentX==.12f);
 deliver("197 1 0.3 0 0");assert(tracking);
 tick=710;heartbeatAt=posAt=attAt=ekfAt=rangeAt=scanAt=peerAt=700;
 loop();assert(holding&&locked&&!tracking);
 mode=5;loop();assert(!holding&&!tracking);
 std::cout<<"PASS: "<<role<<" setpoint latch, bounds, timeout and RC override logic\n";
}
