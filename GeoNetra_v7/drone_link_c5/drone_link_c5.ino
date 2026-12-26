// Arduino ESP32-C5. Hardware UART1 connects to Kakute UART1.
// Arduino library with c_library_v2 in src/ and ardupilotmega/mavlink.h.
#include "config.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_wifi.h>
#include <esp_system.h>
#include <mbedtls/md.h>
#include <ardupilotmega/mavlink.h>
#include <math.h>
#include <inttypes.h>
#include "Recovery.h"
#if !CONFIG_IDF_TARGET_ESP32C5
#error Select ESP32C5 Dev Module
#endif
const char* role=LEADER?"lidar":"gas";
const uint8_t sys=LEADER?1:2;
HardwareSerial fc(1);
WiFiUDP control, payload;
IPAddress pi,other;
uint32_t nonce,heartbeatAt,posAt,attAt,ekfAt,rangeAt,peerAt,commandAt,lastEcho,peerBoot,peerTime;
bool peerPose;float peerX,peerY,peerZ;
bool armed,ekf,tracking,holding,locked=true,outputEnabled;
uint32_t mode;
float vertical,nx,ey,down,vxy,agl,yawDeg,rollDeg,pitchDeg,front=-1,hx,hy,hz;
uint16_t bins[360]; uint32_t hit[360],scanAt;
bool fresh(uint32_t t,uint32_t limit){return t&&millis()-t<limit;}
bool finite3(float a,float b,float c){return isfinite(a)&&isfinite(b)&&isfinite(c);}
bool ready(){
 return armed&&mode==4&&ekf&&fresh(heartbeatAt,1600)&&fresh(posAt,350)&&fresh(ekfAt,1200)
  &&fresh(attAt,350)&&fresh(rangeAt,450)&&agl>=.45f&&agl<=1.5f&&finite3(nx,ey,down)
  &&finite3(yawDeg,rollDeg,pitchDeg)&&fabsf(rollDeg)<15&&fabsf(pitchDeg)<15&&vxy<.55f;
}
void mavSend(mavlink_message_t &m){
 uint8_t b[MAVLINK_MAX_PACKET_LEN];int n=mavlink_msg_to_send_buffer(b,&m);fc.write(b,n);
}
void requestStreams(){
 static int i=0;const int ids[]={32,30,193,132};
 mavlink_message_t m;
 mavlink_msg_command_long_pack(sys,191,&m,sys,1,MAV_CMD_SET_MESSAGE_INTERVAL,0,ids[i],100000,0,0,0,0,0);
 mavSend(m);i=(i+1)%4;
}
void readFC(){
 static mavlink_message_t m;static mavlink_status_t s;
 for(int i=0;i<1000&&fc.available();i++){
  if(!mavlink_parse_char(MAVLINK_COMM_0,fc.read(),&m,&s)||m.sysid!=sys||m.compid!=1)continue;
  switch(m.msgid){
   case MAVLINK_MSG_ID_HEARTBEAT:
    mode=mavlink_msg_heartbeat_get_custom_mode(&m);armed=mavlink_msg_heartbeat_get_base_mode(&m)&128;heartbeatAt=millis();break;
   case MAVLINK_MSG_ID_LOCAL_POSITION_NED:{
    mavlink_local_position_ned_t p;mavlink_msg_local_position_ned_decode(&m,&p);
    if(fresh(posAt,300)&&hypotf(nx-p.x,ey-p.y)>.6f){holding=tracking=false;locked=true;}
    nx=p.x;ey=p.y;down=p.z;vertical=p.vz;vxy=hypotf(p.vx,p.vy);posAt=millis();break;}
   case MAVLINK_MSG_ID_ATTITUDE:{
    mavlink_attitude_t a;mavlink_msg_attitude_decode(&m,&a);
    yawDeg=a.yaw*RAD_TO_DEG;rollDeg=a.roll*RAD_TO_DEG;pitchDeg=a.pitch*RAD_TO_DEG;attAt=millis();break;}
   case MAVLINK_MSG_ID_DISTANCE_SENSOR:{
    mavlink_distance_sensor_t r;mavlink_msg_distance_sensor_decode(&m,&r);
    if(r.orientation==MAV_SENSOR_ROTATION_PITCH_270){
     agl=r.current_distance*.01f;
     rangeAt=r.current_distance>=r.min_distance&&r.current_distance<=r.max_distance&&r.signal_quality!=1?millis():0;
    }break;}
   case MAVLINK_MSG_ID_EKF_STATUS_REPORT:{
    uint16_t flags=mavlink_msg_ekf_status_report_get_flags(&m);
    ekf=(flags&7)==7&&(flags&24)&&(flags&32)&&!(flags&128);ekfAt=millis();break;}
  }
 }
}
bool separationOK(){
 float gap=LEADER?nx-peerX:peerX-nx;
 return peerPose&&fresh(peerAt,450)&&gap>=1.50f&&gap<=2.65f&&fabsf(peerY-ey)<.45f&&fabsf(peerZ-down)<.35f;
}
void target(float x,float y,float z){
 if(!outputEnabled||!ready())return;
 mavlink_message_t m;
 mavlink_msg_set_position_target_local_ned_pack(sys,191,&m,millis(),sys,1,MAV_FRAME_LOCAL_NED,
  0x0DF8,x,y,z,0,0,0,0,0,0,0,0);
 mavSend(m);
}
void holdHere(){
 tracking=false;
 if(!holding){hx=nx;hy=ey;hz=down;holding=true;}
 target(hx,hy,hz);
}
bool auth(const char* body,char* tag){
 uint8_t d[32];auto md=mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
 if(!md||mbedtls_md_hmac(md,(const uint8_t*)PAIR_KEY,strlen(PAIR_KEY),(const uint8_t*)body,strlen(body),d))return false;
 for(int i=0;i<32;i++)sprintf(tag+i*2,"%02x",d[i]);
 return true;
}
void sendSigned(IPAddress dst,const char* msg){
 char tag[65];if(!auth(msg,tag))return;
 control.beginPacket(dst,9010);control.print(tag);control.print(' ');control.print(msg);control.endPacket();
}
void emit(const char* msg){
 payload.beginPacket(pi,9000);payload.print(msg);payload.endPacket();
}
void receive(){
 int n=control.parsePacket();if(n<=0)return;
 char b[300],tag[65],id[12];
 if(n>=sizeof b||n<66){control.read((uint8_t*)b,sizeof b);return;}
 if(control.read((uint8_t*)b,n)!=n)return;
 b[n]=0;char *msg=b+65;
 if(b[64]!=' '||!auth(msg,tag)||memcmp(b,tag,64))return;
 uint32_t boot,t;int go;float x,y,z;
 if(control.remoteIP()==other){
  if(sscanf(msg,"PEER %11s %" SCNu32 " %" SCNu32 " %d %f %f %f",id,&boot,&t,&go,&x,&y,&z)==7&&!strcmp(id,LEADER?"gas":"lidar")&&
    (peerBoot!=boot||t>peerTime)){peerPose=go&&finite3(x,y,z);peerX=x;peerY=y;peerZ=z;peerTime=t;peerBoot=boot;peerAt=millis();}
  return;
 }
 if(control.remoteIP()!=pi||!outputEnabled)return;
 if(sscanf(msg,"%11s %" SCNu32 " %" SCNu32 " %d %f %f %f",id,&boot,&t,&go,&x,&y,&z)!=7||
    strcmp(id,role)||boot!=nonce||t<=lastEcho||millis()-t>400)return;
 lastEcho=t;commandAt=millis();
 if(!ready()){locked=true;return;}
 if(!go){locked=false;holdHere();return;}
 if(locked||!separationOK()||!finite3(x,y,z)||hypotf(nx-x,ey-y)>.48f||fabsf(down-z)>.26f||
    fabsf(yawDeg)>12||(LEADER&&(front<1.5f||!fresh(scanAt,350)))){
  locked=true;holdHere();return;
 }
 holding=false;tracking=true;target(x,y,z);
}
void pollX2(){
 static uint8_t buf[256];static int idx=0;
 for(int j=0;j<512&&Serial0.available();j++){
  uint8_t v=Serial0.read();
  if((idx==0&&v!=0xAA)||(idx==1&&v!=0x55)){idx=0;continue;}
  buf[idx++]=v;
  if(idx<10)continue;
  int count=buf[3];if(!count||count>120){idx=0;continue;}
  if(idx<10+2*count)continue;
  idx=0;
  auto wordAt=[](const uint8_t* p){return uint16_t(p[0]|(p[1]<<8));};
  uint16_t check=0;for(int k=0;k<10+2*count;k+=2)check^=wordAt(buf+k);
  if(check)continue;
  float start=(wordAt(buf+4)>>1)/64.f,end=(wordAt(buf+6)>>1)/64.f;
  if(start>=360||end>=360)continue;
  float span=fmodf(end-start+360,360);
  for(int k=0;k<count;k++){
   int mm=wordAt(buf+10+2*k)/4;if(mm<100||mm>8000)continue;
   float correction=atanf(21.8f*(155.3f-mm)/(155.3f*mm))*RAD_TO_DEG;
   int a=(720+ANGLE_SIGN*(int(lroundf(start+correction+span*k/max(1,count-1)))-FORWARD_BIN))%360;
   bins[a]=mm;hit[a]=millis();
  }
 }
}
void scan(){
 const char* table="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
 char b64[481],j[850];uint8_t raw[360];int coverage[5]={};front=9;
 for(int i=0;i<360;i++){
  bool ok=fresh(hit[i],300);raw[i]=ok?min(254,int(bins[i]/32)):255;
  int angle=i>180?i-360:i;
  if(ok&&angle>=-25&&angle<25){coverage[(angle+25)/10]++;front=fminf(front,bins[i]*.001f);}
 }
 for(int n:coverage)if(n<3)front=-1;
 scanAt=millis();
 for(int i=0;i<360;i+=3){
  int w=raw[i]*65536+raw[i+1]*256+raw[i+2];
  for(int k=0;k<4;k++)b64[i/3*4+k]=table[(w>>(18-6*k))&63];
 }
 b64[480]=0;
 if(!finite3(nx,ey,down)||!finite3(yawDeg,rollDeg,pitchDeg))return;
 snprintf(j,sizeof j,R"({"t":"scan","id":"lidar","x":%.3f,"y":%.3f,"z":%.3f,"pose":%d,"yaw":%.2f,"roll":%.2f,"pitch":%.2f,"front":%.2f,"unit":32,"d":"%s"})",
 nx,ey,-down,ekf&&fresh(posAt,350)&&fresh(ekfAt,1200)&&fresh(attAt,350),yawDeg,rollDeg,pitchDeg,front,b64);
 emit(j);
}
void report(){
 char j[620];
 snprintf(j,sizeof j,"PEER %s %u %u %d %.3f %.3f %.3f",role,unsigned(nonce),unsigned(millis()),ready(),nx,ey,down);sendSigned(other,j);
 if(!finite3(nx,ey,down)||!finite3(yawDeg,rollDeg,pitchDeg)||!isfinite(vxy))return;
 snprintf(j,sizeof j,R"({"id":"%s","boot":%u,"ms":%u,"x":%.3f,"y":%.3f,"z":%.3f,"yaw":%.2f,"speed":%.2f,"alt":%.2f,"ready":%d,"peer":%d,"held":%d,"active":%d,"live":%d,"mode":%u,"front":%.2f,"rssi":%d,"pending":%u,"drops":%u})",
 role,unsigned(nonce),unsigned(millis()),nx,ey,down,yawDeg,vxy,agl,ready(),fresh(peerAt,450),holding,tracking,outputEnabled,unsigned(mode),front,int(WiFi.RSSI()),ferry::count,ferry::drops);
 sendSigned(pi,j);
 snprintf(j,sizeof j,R"({"t":"tel","id":"%s","alt":%.2f,"x":%.3f,"y":%.3f,"z":%.3f,"roll":%.2f,"pitch":%.2f,"yaw":%.2f,"armed":%d,"mode":%u})",role,agl,nx,ey,down,rollDeg,pitchDeg,yawDeg,armed,unsigned(mode));emit(j);
}
bool heaterValid(){
#if defined(ARDUINO) && MQ7_PHASE_INPUT
 return !digitalRead(0);
#else
 return false;
#endif
}
void setup(){
#if defined(ARDUINO) && MQ7_PHASE_INPUT
 if(!LEADER)pinMode(0,INPUT_PULLUP);
#endif
 pi.fromString(PI_ADDRESS);other.fromString(LEADER?FOLLOWER_ADDRESS:LEADER_ADDRESS);
 fc.setRxBufferSize(4096);fc.begin(115200,SERIAL_8N1,4,5);
 if(LEADER){Serial0.setRxBufferSize(2048);Serial0.begin(115200,SERIAL_8N1,6,-1);}
 WiFi.mode(WIFI_STA);
 if(esp_wifi_set_band_mode(WIFI_BAND_MODE_5G_ONLY)!=ESP_OK)return;
 WiFi.setAutoReconnect(true);WiFi.begin(WIFI_NAME,WIFI_PASSWORD);
 ferry::begin();nonce=esp_random();
 outputEnabled=ENABLE_GUIDANCE&&strlen(PAIR_KEY)>=32&&strncmp(PAIR_KEY,"SET_",4)!=0;
}
void loop(){
 static uint32_t last=0,streams=0,sensor=0;static bool connected=false;
 readFC();if(LEADER)pollX2();
 uint32_t now=millis();
 if(now-streams>=1500){streams=now;requestStreams();}
 if(!ready()){tracking=holding=false;locked=true;}
 if(tracking&&(!fresh(commandAt,500)||!separationOK()||(LEADER&&front<1.5f))){
  locked=true;holdHere();
 }
 ferry::tick(pi,WiFi.status()==WL_CONNECTED&&WiFi.channel()>=15);
 if(WiFi.status()!=WL_CONNECTED||WiFi.channel()<15){connected=false;return;}
 if(!connected){control.stop();payload.stop();control.begin(9010);payload.begin(9002);connected=true;}
 for(int i=0;i<4;i++)receive();
 if(now-sensor>=150){
  sensor=now;
  if(LEADER)scan();
  else{
   if(finite3(nx,ey,down)&&finite3(rollDeg,pitchDeg,vxy)&&isfinite(vertical)){
    char j[420];snprintf(j,sizeof j,R"({"t":"gas","id":"gas","cal":false,"mq4_mv":%u,"mq7_mv":%u,"boot":%u,"ms":%u,"pose":%d,"x":%.3f,"y":%.3f,"z":%.3f,"roll":%.2f,"pitch":%.2f,"speed":%.3f,"vz":%.3f,"armed":%d,"alt":%.3f,"range":%d,"heater_sample_valid":%d})",
     unsigned(analogReadMilliVolts(1)),unsigned(analogReadMilliVolts(6)),unsigned(nonce),unsigned(now),
     ekf&&fresh(posAt,350)&&fresh(ekfAt,1200)&&fresh(attAt,350)&&fresh(heartbeatAt,1600),
     nx,ey,down,rollDeg,pitchDeg,vxy,vertical,armed,agl,fresh(rangeAt,450),heaterValid());emit(j);
   }
  }
 }
 if(now-last>=100){last=now;report();}
}
