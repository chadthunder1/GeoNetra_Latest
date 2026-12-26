#pragma once
// Provision separately from the flight-control key. Match on both drones and Pi.
#define RECOVERY_KEY "REPLACE_WITH_RECOVERY_KEY"
#if defined(ARDUINO) || defined(TEST_RECOVERY)
#include <esp_now.h>
#include <mbedtls/md.h>
namespace ferry {
struct Frame { char magic[4],node[12]; uint8_t record[52],tag[16]; };
static_assert(sizeof(Frame)==84,"wire layout");
bool configured(){
 return strlen(RECOVERY_KEY)>=32 && strncmp(RECOVERY_KEY,"REPLACE_",8);
}
bool mac(const void* data,size_t size,uint8_t *tag){
 uint8_t out[32];auto md=mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
 if(!md||mbedtls_md_hmac(md,(const uint8_t*)RECOVERY_KEY,strlen(RECOVERY_KEY),
    (const uint8_t*)data,size,out))return false;
 memcpy(tag,out,16);return true;
}
bool enabled=false;
#ifdef WALL_TRANSMITTER
static_assert(sizeof(hw::Record)==52 && offsetof(hw::Record,crc)==48,"A2 record mismatch");
static_assert(sizeof(NODE_ID)<=12,"Node ID must fit");
uint8_t bc[]={255,255,255,255,255,255};
uint32_t pong=0,prior=0,cursor=0;
void begin(){
 if(!configured()||esp_now_init()!=ESP_OK)return;
 esp_now_peer_info_t p={};memcpy(p.peer_addr,bc,6);p.ifidx=WIFI_IF_STA;p.channel=0;
 enabled=esp_now_add_peer(&p)==ESP_OK;
}
void tick(bool up){
 if(!enabled||!hw::memory||!hw::seq)return;
 uint32_t t=millis();
 if(t-prior<(hw::low?180U:60U))return;
 if(up && t-pong<12000 && !cursor)return;
 prior=t;
 if(!cursor)cursor=hw::seq;
 hw::Record r;bool ok=false;
 uint32_t n=cursor--;
 if(hw::seq-n>=512){cursor=0;return;}
 if(!hw::readSlot(n%512,r,ok)||!ok||r.num!=n)return;
 Frame f={};memcpy(f.magic,"GNR7",4);memcpy(f.node,NODE_ID,sizeof(NODE_ID));memcpy(f.record,&r,52);
 if(mac(&f,68,f.tag))esp_now_send(bc,(const uint8_t*)&f,sizeof f);
}
}
#else
#include "FerryQueue.h"
#endif
#else
namespace ferry {
inline void begin(){}
#ifdef WALL_TRANSMITTER
uint32_t pong;
inline void tick(bool){}
#else
unsigned count=0,drops=0;
inline void tick(IPAddress,bool){}
#endif
}
#endif
