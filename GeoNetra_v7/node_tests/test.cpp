#include "../node_c5/Node.cpp"
int main(){
 using namespace hw;
 hw::begin();assert(memory&&seq==1&&!valid);
 gsKnown=true;sendNodeReport();puts(packet.c_str());
 for(auto &p:peers)p.used=true;
 valid=true;sendNodeReport();puts(packet.c_str());
 trip=true;motion();assert(!valid&&tripped&&post==60);
 for(int i=0;i<65;i++)logEvent(SAMPLE);
 assert(post==0&&seq==62);
 seq=0;post=ARMED;restore();assert(post==0&&seq==62);
 Wire.mem[62*64+63]=0;seq=0;restore();assert(seq==61&&post==1);
 Wire.mem[61*64+4]^=1;seq=0;restore();assert(seq==60&&post==2);
 voltage=1900;clockMS+=300;tick();assert(low);
 voltage=2000;clockMS+=300;tick();assert(!low);
 for(float k:{0.15f,0.55f,1.0f}){
  baseline=1;test(false);count=55;inletSum=55*k;refSum=55;
  inspect(clockMS+4001);assert(vent==(k<0.3?3:k<0.7?2:1));
 }
 test(false);inspect(clockMS+4001);assert(vent==UNCERTAIN);
}
