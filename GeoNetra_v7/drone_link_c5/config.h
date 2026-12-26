#pragma once
// Build separately for each companion. Keep guidance OFF during integration.
#define LEADER 1
#define ENABLE_GUIDANCE 0
#define WIFI_NAME "SET_5GHZ_SSID"
#define WIFI_PASSWORD "SET_PASSWORD"
#define PAIR_KEY "SET_THE_SAME_RANDOM_SECRET_AS_GN_KEY"
#define PI_ADDRESS "192.168.50.4"
#define LEADER_ADDRESS "192.168.50.11"
#define FOLLOWER_ADDRESS "192.168.50.12"
// Forward bin and direction must be verified on a stationary target.
#define FORWARD_BIN 0
#define ANGLE_SIGN 1
#define MQ7_PHASE_INPUT 0  // follower GPIO0, isolated 3.3 V active-low valid-window signal
