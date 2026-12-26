#pragma once
#include <Wire.h>
#include <Preferences.h>
#include <stddef.h>

// A2 carrier. All I2C addresses are 7-bit.
namespace hw {
constexpr uint8_t TRIP=0, VIN=5, FRAM=0x50, ACC=0x19, INLET=0x25, REF=0x26;
Preferences nv;
bool persistent=false, valid=false, imu=false, low=false, memory=false, tripped=false;
float chain=NODE_CHAINAGE, baseline=0, ratio=-1;
int16_t xyz[3]={}, home[3]={};
uint16_t vin=0,ch4=0,co=0;
uint32_t boot=0,seq=0,epoch=0;
enum Event { SAMPLE, START, OPENED, SHOCK, TILT, FAULT, SURVEY, SAG, RECOVER, INSPECT, REARM };
enum Vent { UNKNOWN, NORMAL_RESPONSE, SUSPECT, STRONG_RESTRICTION, UNCERTAIN, RUNNING };
uint8_t vent=UNKNOWN;
bool bus(uint8_t id,uint16_t reg,void *p,size_t n,bool write=false,bool wide=false){
 Wire.beginTransmission(id);
 if(wide) Wire.write(uint8_t(reg>>8));
 Wire.write(uint8_t(reg));
 if(write&&n) Wire.write((const uint8_t*)p,n);
 if(Wire.endTransmission(write)!=0)return false;
 if(write)return true;
 if(Wire.requestFrom(id,n)!=n)return false;
 for(size_t i=0;i<n;i++) ((uint8_t*)p)[i]=Wire.read();
 return true;
}
bool command(uint8_t id,uint16_t cmd){
 return bus(id,cmd,nullptr,0,true,true);
}
uint8_t crc8(const uint8_t *b,int n){
 uint8_t c=255;
 while(n--){c^=*b++;for(int j=0;j<8;j++)c=(c&128)?(c<<1)^0x31:c<<1;}
 return c;
}
uint32_t checksum(const void* p,size_t n){
 uint32_t c=~0U;auto b=(const uint8_t*)p;
 while(n--){c^=*b++;for(int j=0;j<8;j++)c=(c>>1)^((c&1)?0xEDB88320U:0);}
 return ~c;
}
// Each 64-byte slot has a separate last-byte commit marker.
// post = 0xffff while armed, then remaining records before freeze.
struct Record {
 uint32_t magic,num,boot,ms,epoch;
 float chain,ratio;
 int16_t x,y,z;
 uint16_t vin,methane,carbon,post;
 uint8_t event,flags,vent,version;
 uint32_t crc;
};
static_assert(sizeof(Record)<=63,"FRAM slot overflow");
constexpr uint16_t ARMED=65535;
uint16_t post=ARMED;
bool readSlot(int slot,Record &r,bool &ok){
 uint8_t b[64];
 if(!bus(FRAM,slot*64,b,64,false,true))return false;
 memcpy(&r,b,sizeof r);
 ok=b[63]==0xA5 && r.magic==0x474E4132 && r.version==2 &&
 r.num%512==uint32_t(slot) && checksum(&r,offsetof(Record,crc))==r.crc;
 return true;
}
void restore(){
 Record r; bool ok;
 for(int i=0;i<512;i++){
  if(!readSlot(i,r,ok))return;
  if(ok && r.num>seq){seq=r.num;post=r.post;}
 }
 memory=true;
}
void logEvent(uint8_t e){
 if(!memory||!post)return;
 uint16_t next=post;
 if(e==REARM)next=ARMED;
 else if(post!=ARMED)next--;
 else if(e==OPENED||e==SHOCK||e==TILT||e==SAG||e==FAULT)next=60;
 Record r={};
 r.magic=0x474E4132;r.num=seq+1;r.boot=boot;r.ms=millis();r.epoch=epoch;
 r.chain=chain;r.ratio=ratio;r.x=xyz[0];r.y=xyz[1];r.z=xyz[2];
 r.vin=vin;r.methane=ch4;r.carbon=co;r.event=e;r.vent=vent;r.post=next;
 r.flags=valid|(imu<<1)|(low<<2)|(tripped<<3);r.version=2;
 r.crc=checksum(&r,offsetof(Record,crc));
 uint16_t addr=(r.num%512)*64;
 uint8_t mark=0;
 if(!bus(FRAM,addr+63,&mark,1,true,true)||!bus(FRAM,addr,&r,sizeof r,true,true)){
  memory=false;return;
 }
 mark=0xA5;Record v;bool ok;
 memory=bus(FRAM,addr+63,&mark,1,true,true)&&readSlot(r.num%512,v,ok)&&ok&&v.num==r.num;
 if(memory){seq=r.num;post=next;}
}
bool initAcc(){
 uint8_t id=0,a=0x57,b=0x98; // 100 Hz, BDU, +/-4 g high resolution
 return bus(ACC,15,&id,1)&&id==0x33&&bus(ACC,0x23,&b,1,true)&&bus(ACC,0x20,&a,1,true);
}
bool sampleAcc(){
 uint8_t b[6];
 if(!bus(ACC,0xA8,b,6))return false;
 for(int i=0;i<3;i++)xyz[i]=int16_t(b[2*i]|(b[2*i+1]<<8))/8;
 return true;
}
long magnitude(){
 long v=0;for(int i=0;i<3;i++)v+=long(xyz[i])*xyz[i];return v;
}
void invalidate(uint8_t reason){
 valid=false;logEvent(reason);Serial.printf("Anchor withheld, event=%u\n",reason);
}
void motion(){
 static unsigned tilt=0;
 bool open=digitalRead(TRIP);
 if(open&&!tripped){
  tripped=true;invalidate(OPENED);
  if(persistent)nv.putUInt("trip",1);
 }
 bool was=imu;
 imu=(was||initAcc())&&sampleAcc();
 if(!imu){if(was)invalidate(FAULT);return;}
 if(!valid){tilt=0;return;}
 long d=0;
 for(int i=0;i<3;i++){long z=xyz[i]-home[i];d+=z*z;}
 if(magnitude()>2500L*2500)invalidate(SHOCK);
 else if(d>350L*350){if(++tilt>=15)invalidate(TILT);}
 else tilt=0;
}
bool pressure(uint8_t id,float &pa){
 uint8_t b[9];
 if(Wire.requestFrom(id,size_t(9))!=9)return false;
 for(auto &v:b)v=Wire.read();
 for(int i=0;i<9;i+=3)if(crc8(b+i,2)!=b[i+2])return false;
 int scale=b[6]*256+b[7];if(!scale)return false;
 pa=int16_t(b[0]*256+b[1])/float(scale);
 return fabsf(pa)<490;
}
uint32_t began,lastP;
float inletSum,refSum;
int count;
bool calibrating;
void stopP(){command(INLET,0x3FF9);command(REF,0x3FF9);}
void test(bool cal){
 if(vent==RUNNING)return;
 if(low){vent=UNCERTAIN;ratio=-1;return;}
 ratio=-1;vent=UNCERTAIN;
 if(!command(INLET,0x362F)||!command(REF,0x362F)){stopP();logEvent(INSPECT);return;}
 began=lastP=millis();calibrating=cal;vent=RUNNING;count=0;inletSum=refSum=0;
}
void inspect(uint32_t now){
 if(vent!=RUNNING)return;
 if(!low&&now-began<4000){
  if(now-began<500||now-lastP<50)return;
  lastP=now;float a,b;
  if(pressure(INLET,a)&&pressure(REF,b)&&b>=5&&a>=-0.5f){
   inletSum+=fmaxf(0,a);refSum+=b;count++;
  }
  return;
 }
 stopP();vent=UNCERTAIN;
 if(!low&&count>=50){
  ratio=inletSum/refSum;
  if(calibrating&&ratio>0.1f&&ratio<4&&persistent&&nv.putFloat("base",ratio)==4){
   baseline=ratio;Serial.println("Baseline saved");
  }
  if(!calibrating&&baseline>0){
   float k=ratio/baseline;
   vent=k>1.4f?UNCERTAIN:k<0.3f?STRONG_RESTRICTION:k<0.7f?SUSPECT:NORMAL_RESPONSE;
  }
 }
 Serial.printf("vent=%d ratio=%.3f baseline=%.3f samples=%d\n",vent,ratio,baseline,count);
 logEvent(INSPECT);
}
void console(const char *s){
 if(!strcmp(s,"INFO")){
  Serial.printf("valid=%d chain=%.2f epoch=%u trip=%d imu=%d fram=%d seq=%u post=%u vin=%u eco=%d vent=%u base=%.3f\n",valid,chain,epoch,tripped,imu,memory,seq,post,vin,low,vent,baseline);
 }
 else if(!strcmp(s,"BASE"))test(true);
 else if(!strcmp(s,"TEST"))test(false);
 else if(!strcmp(s,"REARM")&&memory&&!tripped&&valid){post=ARMED;logEvent(REARM);}
 else if(!strncmp(s,"SURVEY ",7)){
  char *end;float m=strtof(s+7,&end);
  if(*end||end==s+7||!isfinite(m)||m<0||m>100000||low||digitalRead(TRIP)||!imu||
     !sampleAcc()||magnitude()<850L*850||magnitude()>1150L*1150||!persistent){
   Serial.println("Survey rejected");return;
  }
  if(nv.putFloat("m",m)!=4||nv.putUInt("epoch",epoch+1)!=4)return;
  if(nv.putUInt("trip",0)!=4)return;
  epoch++;chain=m;memcpy(home,xyz,sizeof home);tripped=false;valid=true;
  logEvent(SURVEY);Serial.println("Survey accepted");
 }
 else if(!strcmp(s,"DUMP")&&memory){
  Serial.println("seq,boot,ms,epoch,m,flags,event,xmg,ymg,zmg,vin,methane,co,vent,ratio,post");
  for(uint32_t n=seq>511?seq-511:1;n<=seq;n++){
   Record r;bool ok;
   if(readSlot(n%512,r,ok)&&ok&&r.num==n)
    Serial.printf("%u,%u,%u,%u,%.2f,%u,%u,%d,%d,%d,%u,%u,%u,%u,%.3f,%u\n",n,r.boot,r.ms,r.epoch,r.chain,r.flags,r.event,r.x,r.y,r.z,r.vin,r.methane,r.carbon,r.vent,r.ratio,r.post);
  }
 }
}
void sample(){
 vin=analogReadMilliVolts(VIN)*5/2;
 ch4=analogReadMilliVolts(1);co=analogReadMilliVolts(4);
}
void begin(){
 pinMode(TRIP,INPUT_PULLUP);pinMode(10,OUTPUT);digitalWrite(10,HIGH);
 Wire.begin(23,24,100000);Wire.setTimeOut(15);
 persistent=nv.begin("geoA2",false);
 if(persistent){
  chain=nv.getFloat("m",chain);epoch=nv.getUInt("epoch",0);
  baseline=nv.getFloat("base",0);boot=nv.getUInt("boot",0)+1;
  persistent=nv.putUInt("boot",boot)==4;
 }
 stopP();restore();imu=initAcc();delay(30);sample();
 tripped=digitalRead(TRIP)||(persistent&&nv.getUInt("trip",0));
 if(tripped&&persistent)nv.putUInt("trip",1);
 low=vin<4850;
 logEvent(tripped?OPENED:low?SAG:START);
}
void tick(){
 static uint32_t tm=0,ts=0,tl=0;
 uint32_t now=millis();
 if(now-tm>=20){tm=now;motion();}
 if(now-ts>=250){
  ts=now;sample();
  if(!low&&vin<4850){low=true;stopP();logEvent(SAG);}
  else if(low&&vin>4950){low=false;logEvent(RECOVER);}
 }
 inspect(now);
 if(now-tl>=(low&&post==ARMED?5000U:1000U)){tl=now;logEvent(SAMPLE);}
 static char line[64];static unsigned pos=0;
 while(Serial.available()){
  char c=Serial.read();
  if(c=='\n'){line[pos]=0;console(line);pos=0;}
  else if(c!='\r'&&pos<63)line[pos++]=c;
 }
}
}
