HTTP_PORT = 6001

UDP_RX_IP = "0.0.0.0"
UDP_RX_PORT = 5005          # auto -> server (telemetry)
UDP_TX_PORT = 5006          # server -> cars (broadcast listen port in ns-3 app)

# Demo / control settings
SPEED_THRESHOLD = 15.0
SLOW_SPEED = 10.0
SLOW_DURATION_MS = 8000
COMMAND_COOLDOWN_S = 2.0

HIGH_DESIRED_DECEL = 3.0
CRITICAL_DESIRED_DECEL = 5.5

LOOKAHEAD_MAX_AHEAD = 3
LOOKAHEAD_MAX_DISTANCE_M = 80.0
LOOKAHEAD_STOP_SPEED_MPS = 1.0
LOOKAHEAD_PREVENTIVE_DECEL = 2.5

# Broadcast target:
# - "255.255.255.255" sometimes works only in bridged mode
# - on host-only networks you may need something like "192.168.56.255"
BROADCAST_IP = "255.255.255.255"
