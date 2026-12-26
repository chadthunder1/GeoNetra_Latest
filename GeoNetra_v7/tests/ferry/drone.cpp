#include "Arduino.h"
#define TEST_RECOVERY
#include "Recovery.h"
int main(){
 ferry::Frame f;assert(fread(&f,1,sizeof f,stdin)==sizeof f);
 ferry::add(f);ferry::add(f);assert(ferry::count==1);
 f.tag[4]^=1;ferry::add(f);assert(ferry::count==1);
}
