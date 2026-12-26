// Included within namespace ferry. Only queue bytes in the Wi-Fi task.
QueueHandle_t rx;
constexpr unsigned CAP=512;
Frame cache[CAP];
uint8_t delivered[CAP][16];
unsigned head=0,count=0,drops=0,done=0;
WiFiUDP udp;
bool bound=false;
void onFrame(const esp_now_recv_info_t*,const uint8_t* bytes,int len){
 if(len==sizeof(Frame)&&!memcmp(bytes,"GNR7",4))xQueueSend(rx,bytes,0);
}
void begin(){
 if(!configured())return;
 rx=xQueueCreate(8,sizeof(Frame));
 enabled=rx&&esp_now_init()==ESP_OK&&esp_now_register_recv_cb(onFrame)==ESP_OK;
}
void add(const Frame &f){
 uint8_t expected[16];
 if(!mac(&f,68,expected)||memcmp(f.tag,expected,16))return;
 for(unsigned i=0;i<CAP;i++)if(!memcmp(f.tag,delivered[i],16))return;
 for(unsigned i=0;i<count;i++)if(!memcmp(cache[(head+i)%CAP].tag,f.tag,16))return;
 if(count==CAP){drops++;return;}
 cache[(head+count++)%CAP]=f;
}
void tick(IPAddress dst,bool online){
 if(!enabled)return;
 Frame f;
 if(xQueueReceive(rx,&f,0))add(f);
 if(!online){if(bound)udp.stop();bound=false;return;}
 if(!bound)bound=udp.begin(9021);
 if(!bound)return;
 static uint32_t last=0;
 int len=udp.parsePacket();
 if(len>0){
  uint8_t a[36],expected[16];
  if(udp.read(a,sizeof a)==36&&len==36&&count&&udp.remoteIP()==dst&&!memcmp(a,"ACK7",4)&&
     !memcmp(a+4,cache[head].tag,16)&&mac(a,20,expected)&&!memcmp(a+20,expected,16)){
   memcpy(delivered[done++%CAP],a+4,16);head=(head+1)%CAP;count--;last=0;
  }
 }
 if(count&&(!last||millis()-last>=350)){
  last=millis();
  if(udp.beginPacket(dst,9020)){udp.write((const uint8_t*)&cache[head],sizeof(Frame));udp.endPacket();}
 }
}
}
