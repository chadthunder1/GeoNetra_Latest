#include <math.h>
#include "Arduino.h"
#define TEST_RECOVERY
#define WALL_TRANSMITTER
#define NODE_ID "N1"
#define NODE_CHAINAGE 8.0f
#include "../../node_c5/Hardware.h"
#include "Recovery.h"
int main(){
 hw::begin();hw::logEvent(hw::OPENED);clockMS=15000;ferry::begin();ferry::tick(false);
}
