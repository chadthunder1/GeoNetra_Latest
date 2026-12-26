#pragma once
#include <bits/stdc++.h>
#define F(x) x
#define INPUT_PULLUP 1
#define OUTPUT 1
#define HIGH 1
#define SOC_WIFI_SUPPORT_5G 1
#define WIFI_BAND_MODE_5G_ONLY 1
#define WIFI_AP_STA 1
#define WIFI_OFF 0
#define WL_CONNECTED 1
#define ESP_OK 0
using wifi_second_chan_t=int;
uint32_t clockMS=0;
bool trip=false;
int voltage=2000;
uint32_t millis(){return clockMS;}
uint32_t micros(){return clockMS*1000;}
int digitalRead(int){return trip;}
int analogReadMilliVolts(int){return voltage;}
void pinMode(int,int){}
void digitalWrite(int,int){}
void delay(int d){clockMS+=d;}
struct {template<class... T> void printf(T... t){} template<class T>void print(T){} template<class...T>void println(T... t){} int available(){return 0;} int read(){return 0;}void begin(int){}} Serial;
struct Preferences{bool begin(const char*,bool){return true;}unsigned getUInt(const char*,unsigned v){return v;} float getFloat(const char*,float v){return v;}int putUInt(const char*,unsigned){return 4;}int putFloat(const char*,float){return 4;}};
struct {
 uint8_t mem[32768]={},q[128];int i=0,addr=0,dev=0;
 void begin(int,int,int){}void setTimeOut(int){}
 void beginTransmission(int d){dev=d;i=0;}
 void write(uint8_t b){q[i++]=b;}
 void write(const uint8_t *b,size_t n){while(n--)write(*b++);}
 int endTransmission(bool=true){
 if(dev==80){addr=q[0]*256+q[1];if(i>2)memcpy(mem+addr,q+2,i-2);}
 return 0;}
 size_t requestFrom(uint8_t d,size_t n){dev=d;i=0;return n;}
 uint8_t read(){return dev==80?mem[addr++]:0;}
} Wire;
struct IPAddress{int v[4];IPAddress(int a=0,int b=0,int c=0,int d=0):v{a,b,c,d}{}int &operator[](int i){return v[i];}bool operator==(IPAddress b)const{return !memcmp(v,b.v,sizeof v);}bool operator!=(IPAddress b)const{return !(*this==b);}bool fromString(const char*){return true;}std::string toString(){return "1.2.3.4";}};
std::string packet;
struct WiFiUDP{int beginPacket(IPAddress,int){return 1;}void write(const uint8_t *b,size_t n){packet.assign((const char*)b,n);}int endPacket(){return 1;}void begin(int){}int parsePacket(){return 0;}int read(uint8_t*,int){return 0;}IPAddress remoteIP(){return {};}};
struct{int status(){return 1;}int RSSI(){return -60;}IPAddress localIP(){return {};}IPAddress softAPIP(){return {};}void mode(int){}bool softAP(const char*,const char*,int,int,int){return true;}void begin(const char*,const char*){}void reconnect(){}} WiFi;
struct wifi_sta_list_t{int num=0;struct{uint8_t mac[6];int rssi;}sta[4];};
int esp_wifi_ap_get_sta_list(wifi_sta_list_t*){return 0;}
void esp_wifi_get_channel(uint8_t *p,int*){*p=36;}
int esp_wifi_set_band_mode(int){return 0;}
