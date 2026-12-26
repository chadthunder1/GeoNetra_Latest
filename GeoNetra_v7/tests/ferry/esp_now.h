struct esp_now_recv_info_t{};
struct esp_now_peer_info_t {uint8_t peer_addr[6];int ifidx;int channel;};
#define WIFI_IF_STA 0
int esp_now_init(){return 0;}
int esp_now_add_peer(esp_now_peer_info_t*){return 0;}
int esp_now_send(uint8_t*,const uint8_t*d,size_t n){fwrite(d,1,n,stdout);return 0;}
template<class T>int esp_now_register_recv_cb(T){return 0;}
using QueueHandle_t=int;
int xQueueCreate(int,int){return 1;}
int xQueueReceive(int,void*,int){return 0;}
int xQueueSend(int,const void*,int){return 1;}
