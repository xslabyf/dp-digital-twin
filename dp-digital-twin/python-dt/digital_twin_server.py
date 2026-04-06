import socket
import json
import time
import threading
from flask import Flask, request, jsonify
from werkzeug.serving import make_server

# ======================================
#            CONFIG
# ======================================

HTTP_PORT = 6001

UDP_RX_IP = "0.0.0.0"
UDP_RX_PORT = 5005          # auto -> server (telemetria)

UDP_TX_PORT = 5006          # server -> autá (broadcast listen port v ns-3 appke)

# Demo pravidlo
SPEED_THRESHOLD = 15.0      # m/s (príklad) - uprav si
SLOW_SPEED = 10.0           # m/s
SLOW_DURATION_MS = 8000     # ako dlho má auto držať override
COMMAND_COOLDOWN_S = 2.0    # aby server neposielal stále dokola

# Broadcast target:
# - "255.255.255.255" niekedy funguje len v bridged,
# - pri host-only často treba napr. "192.168.56.255" (podľa tvojej siete).
BROADCAST_IP = "255.255.255.255"


# ======================================
#            VEHICLE CLASS
# ======================================

class Vehicle:
    def __init__(self, veh_id, timestamp, lat, lon, speed, heading,
                 lane_id=None, lane_index=None, lane_pos=None,
                 leader_id=None, leader_gap=None,
                 edge_id=None, accel=None):
        self.veh_id = veh_id
        self.timestamp = timestamp
        self.latitude = lat
        self.longitude = lon
        self.speed = speed
        self.heading = heading
        self.lane_id = lane_id
        self.lane_index = lane_index
        self.lane_pos = lane_pos
        self.leader_id = leader_id
        self.leader_gap = leader_gap
        self.edge_id = edge_id
        self.accel = accel

        # computed metrics
        self.headway = None
        self.ttc = None
        self.drac = None

        self.ego_timestamp_ms = None
        self.leader_timestamp_ms = None
        self.pair_age_diff_ms = None

        self.headway_risk = "UNKNOWN"
        self.ttc_risk = "UNKNOWN"
        self.drac_risk = "UNKNOWN"
        self.overall_risk = "UNKNOWN"

        self.last_update_time = timestamp

        self.prev_speed_1 = None
        self.prev_timestamp_1 = None

        self.prev_speed_2 = None
        self.prev_timestamp_2 = None

    def update(self, timestamp, lat, lon, speed, heading,
               lane_id=None, lane_index=None, lane_pos=None,
               leader_id=None, leader_gap=None,
               edge_id=None, accel=None):
        self.prev_speed_2 = self.prev_speed_1
        self.prev_timestamp_2 = self.prev_timestamp_1

        self.prev_speed_1 = self.speed
        self.prev_timestamp_1 = self.timestamp

        self.timestamp = timestamp
        self.latitude = lat
        self.longitude = lon
        self.speed = speed
        self.heading = heading
        self.lane_id = lane_id
        self.lane_index = lane_index
        self.lane_pos = lane_pos
        self.leader_id = leader_id
        self.leader_gap = leader_gap
        self.edge_id = edge_id
        self.accel = accel

        self.last_update_time = timestamp


# ======================================
#         DIGITAL TWIN CLASS
# ======================================

class DigitalTwin:
    def __init__(self, broadcast_ip, udp_tx_port):
        self.vehicles = {}
        self.last_command_time = {}

        self.broadcast_ip = broadcast_ip
        self.udp_tx_port = udp_tx_port

        self.tx_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.tx_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    def update_vehicle_state(self, veh_id, timestamp, lat, lon, speed, heading,
                             lane_id=None, lane_index=None, lane_pos=None,
                             leader_id=None, leader_gap=None, edge_id=None, accel=None):
        if veh_id not in self.vehicles:
            self.vehicles[veh_id] = Vehicle(
                veh_id=veh_id,
                timestamp=timestamp,
                lat=lat,
                lon=lon,
                speed=speed,
                heading=heading,
                lane_id=lane_id,
                lane_index=lane_index,
                lane_pos=lane_pos,
                leader_id=leader_id,
                leader_gap=leader_gap,
                edge_id=edge_id,
                accel=accel
            )
        else:
            self.vehicles[veh_id].update(
                timestamp=timestamp,
                lat=lat,
                lon=lon,
                speed=speed,
                heading=heading,
                lane_id=lane_id,
                lane_index=lane_index,
                lane_pos=lane_pos,
                leader_id=leader_id,
                leader_gap=leader_gap,
                edge_id=edge_id,
                accel=accel
            )

    def group_vehicles_by_lane(self):
        lane_groups = {}

        for vehicle in self.vehicles.values():
            if vehicle.lane_id is None or vehicle.lane_pos is None:
                continue

            lane_groups.setdefault(vehicle.lane_id, []).append(vehicle)

        for lane_id, vehicles in lane_groups.items():
            vehicles.sort(key=lambda v: v.lane_pos)

        return lane_groups

    def get_lane_leaders(self):
        lane_groups = self.group_vehicles_by_lane()
        leaders = {}

        for lane_id, vehicles in lane_groups.items():
            for i, vehicle in enumerate(vehicles):
                leader = vehicles[i + 1] if i + 1 < len(vehicles) else None
                leaders[vehicle.veh_id] = leader

        return leaders

    def compute_ttc(self):
        for vehicle in self.vehicles.values():
            vehicle.ttc = None

            if not vehicle.leader_id:
                continue

            if vehicle.leader_gap is None or vehicle.leader_gap < 0:
                continue

            leader = self.vehicles.get(vehicle.leader_id)
            if leader is None:
                continue

            if vehicle.speed is None or leader.speed is None:
                continue

            try:
                ego_speed = float(vehicle.speed)
                leader_speed = float(leader.speed)
                gap = float(vehicle.leader_gap)
            except Exception:
                continue

            relative_speed = ego_speed - leader_speed

            if relative_speed > 0 and gap > 0:
                vehicle.ttc = gap / relative_speed
            else:
                vehicle.ttc = float("inf")

    def compute_headway(self):
        for vehicle in self.vehicles.values():
            vehicle.headway = None

            if vehicle.leader_gap is None:
                continue

            if vehicle.speed is None:
                continue

            try:
                gap = float(vehicle.leader_gap)
                ego_speed = float(vehicle.speed)
            except Exception:
                continue

            if gap < 0:
                continue

            if ego_speed > 0:
                vehicle.headway = gap / ego_speed
            else:
                vehicle.headway = float("inf")

    def compute_drac(self):
        for vehicle in self.vehicles.values():
            vehicle.drac = None

            if not vehicle.leader_id:
                continue

            if vehicle.leader_gap is None or vehicle.leader_gap < 0:
                continue

            leader = self.vehicles.get(vehicle.leader_id)
            if leader is None:
                continue

            if vehicle.speed is None or leader.speed is None:
                continue

            try:
                ego_speed = float(vehicle.speed)
                leader_speed = float(leader.speed)
                gap = float(vehicle.leader_gap)
            except Exception:
                continue

            relative_speed = ego_speed - leader_speed

            if relative_speed > 0 and gap > 0:
                vehicle.drac = (relative_speed ** 2) / (2.0 * gap)
            else:
                vehicle.drac = 0.0

    def print_lane_groups(self):
        lane_groups = self.group_vehicles_by_lane()

        for lane_name, vehicles in lane_groups.items():
            ordered = [(v.veh_id, round(v.lane_pos, 2)) for v in vehicles]
            print(f"{lane_name}: {ordered}")

    def print_safety_metrics(self):
        for vehicle in self.vehicles.values():
            if vehicle.leader_id:
                print(
                    f"{vehicle.veh_id} | leader={vehicle.leader_id} | "
                    f"gap={vehicle.leader_gap} | headway={vehicle.headway} | "
                    f"ttc={vehicle.ttc} | drac={vehicle.drac}"
                )

    def debug_metrics_for_vehicle(self, veh_id):
        vehicle = self.vehicles.get(veh_id)
        if vehicle is None:
            print(f"{veh_id} not found")
            return

        if not vehicle.leader_id:
            print(f"{veh_id} has no leader")
            return

        leader = self.vehicles.get(vehicle.leader_id)
        if leader is None:
            print(f"{veh_id} leader {vehicle.leader_id} not found")
            return

        try:
            gap = float(vehicle.leader_gap)
            ego_speed = float(vehicle.speed)
            leader_speed = float(leader.speed)
        except Exception:
            print(f"{veh_id} invalid numeric values")
            return

        print(f"[DEBUG] {veh_id} -> {leader.veh_id}")
        print(f"gap={gap}")
        print(f"ego_speed={ego_speed}")
        print(f"leader_speed={leader_speed}")

        if ego_speed > 0:
            print(f"manual_headway={gap / ego_speed}")
        else:
            print("manual_headway=inf")

        rel_speed = ego_speed - leader_speed
        if rel_speed > 0 and gap > 0:
            print(f"manual_ttc={gap / rel_speed}")
            print(f"manual_drac={(rel_speed ** 2) / (2.0 * gap)}")
        else:
            print("manual_ttc=inf")
            print("manual_drac=0.0")

        print(f"stored_headway={vehicle.headway}")
        print(f"stored_ttc={vehicle.ttc}")
        print(f"stored_drac={vehicle.drac}")
        print(f"ego_timestamp={vehicle.timestamp}")
        print(f"leader_timestamp={leader.timestamp}")

    def compute_timestamp_diagnostics(self):
        for vehicle in self.vehicles.values():
            vehicle.ego_timestamp_ms = vehicle.timestamp
            vehicle.leader_timestamp_ms = None
            vehicle.pair_age_diff_ms = None

            if not vehicle.leader_id:
                continue

            leader = self.vehicles.get(vehicle.leader_id)
            if leader is None:
                continue

            vehicle.leader_timestamp_ms = leader.timestamp

            try:
                ego_ts = float(vehicle.timestamp)
                leader_ts = float(leader.timestamp)
                vehicle.pair_age_diff_ms = abs(ego_ts - leader_ts)
            except Exception:
                vehicle.pair_age_diff_ms = None

    def evaluate_headway_risk(self, vehicle):
        if vehicle.headway is None:
            return "UNKNOWN"

        # headway is supportive, not the main trigger
        if vehicle.headway < 1.0:
            return "HIGH"
        elif vehicle.headway < 2.0:
            return "MEDIUM"
        else:
            return "LOW"

    def evaluate_ttc_risk(self, vehicle):
        if vehicle.ttc is None:
            return "UNKNOWN"

        if vehicle.ttc == float("inf"):
            return "LOW"

        if vehicle.ttc < 1.0:
            return "CRITICAL"
        elif vehicle.ttc < 1.5:
            return "HIGH"
        elif vehicle.ttc < 3.0:
            return "MEDIUM"
        else:
            return "LOW"

    def evaluate_drac_risk(self, vehicle):
        if vehicle.drac is None:
            return "UNKNOWN"

        if vehicle.drac >= 6.0:
            return "CRITICAL"
        elif vehicle.drac >= 3.4:
            return "HIGH"
        elif vehicle.drac >= 1.5:
            return "MEDIUM"
        else:
            return "LOW"

    def evaluate_overall_risk(self, vehicle):
        h = self.evaluate_headway_risk(vehicle)
        t = self.evaluate_ttc_risk(vehicle)
        d = self.evaluate_drac_risk(vehicle)

        vehicle.headway_risk = h
        vehicle.ttc_risk = t
        vehicle.drac_risk = d

        if h == "UNKNOWN" and t == "UNKNOWN" and d == "UNKNOWN":
            vehicle.overall_risk = "UNKNOWN"
            return "UNKNOWN"

        # CRITICAL: imminent / very severe
        if t == "CRITICAL" or d == "CRITICAL":
            vehicle.overall_risk = "CRITICAL"
            return "CRITICAL"

        if t == "HIGH" and d == "HIGH":
            vehicle.overall_risk = "CRITICAL"
            return "CRITICAL"

        # HIGH: dynamic conflict present
        if t == "HIGH" or d == "HIGH":
            vehicle.overall_risk = "HIGH"
            return "HIGH"

        if t == "MEDIUM" and d == "MEDIUM":
            vehicle.overall_risk = "HIGH"
            return "HIGH"

        # MEDIUM: warning / caution
        if h == "HIGH" or t == "MEDIUM" or d == "MEDIUM" or h == "MEDIUM":
            vehicle.overall_risk = "MEDIUM"
            return "MEDIUM"

        vehicle.overall_risk = "LOW"
        return "LOW"

    def evaluate_all_risks(self):
        for vehicle in self.vehicles.values():
            self.evaluate_overall_risk(vehicle)

    def should_intervene(self, vehicle):
        if vehicle is None:
            return False

        if vehicle.overall_risk != "HIGH":
            return False

        if not vehicle.leader_id:
            return False

        if vehicle.pair_age_diff_ms is None:
            return False

        if vehicle.pair_age_diff_ms > 300:
            return False

        return True

    def choose_dt_command(self, vehicle):
        if vehicle is None:
            return None

        if not vehicle.leader_id:
            return None

        leader = self.vehicles.get(vehicle.leader_id)
        if leader is None:
            return None

        if vehicle.pair_age_diff_ms is None or vehicle.pair_age_diff_ms > 300:
            return None

        try:
            leader_speed = max(0.0, float(leader.speed))
        except Exception:
            return None

        if vehicle.overall_risk == "CRITICAL":
            return {
                "speed": 0.0,
                "duration_ms": 900
            }

        if vehicle.overall_risk == "HIGH":
            return {
                "speed": 0.0,
                "duration_ms": 1200
            }

        return None

    def debug_print_high_risk_vehicles(self):
        found = False

        for vehicle in self.vehicles.values():
            if vehicle.overall_risk != "CRITICAL":
                continue

            found = True

            print("\n================ HIGH RISK VEHICLE ================")
            print(f"veh_id={vehicle.veh_id}")
            print(f"leader_id={vehicle.leader_id}")
            print(f"lane_id={vehicle.lane_id}")
            print(f"lane_pos={vehicle.lane_pos}")
            print(f"speed={vehicle.speed}")
            print(f"gap={vehicle.leader_gap}")
            print(f"headway={vehicle.headway}")
            print(f"ttc={vehicle.ttc}")
            print(f"drac={vehicle.drac}")
            print(f"headway_risk={vehicle.headway_risk}")
            print(f"ttc_risk={vehicle.ttc_risk}")
            print(f"drac_risk={vehicle.drac_risk}")
            print(f"overall_risk={vehicle.overall_risk}")
            print(f"ego_timestamp={vehicle.ego_timestamp_ms}")
            print(f"leader_timestamp={vehicle.leader_timestamp_ms}")
            print(f"pair_age_diff_ms={vehicle.pair_age_diff_ms}")
            print("==================================================\n")



    def send_slow_command(self, target_id: str, speed: float, duration_ms: int):
        msg = {
            "targetId": target_id,
            "cmd": "SLOW",
            "speed": float(speed),
            "durationMs": int(duration_ms),
            "serverTs": int(time.time() * 1000)
        }
        payload = json.dumps(msg).encode("utf-8")
        self.tx_sock.sendto(payload, (self.broadcast_ip, self.udp_tx_port))
        print(f"📣 [CMD] broadcast -> {self.broadcast_ip}:{self.udp_tx_port} | {msg}")


# ======================================
#     HTTP SERVER – prijme SUMO mapu
# ======================================

app = Flask(__name__)
map_received = False


@app.route("/upload_map", methods=["POST"])
def upload_map():
    global map_received

    xml_map = request.data.decode("utf-8")

    with open("received_map.net.xml", "w") as f:
        f.write(xml_map)

    print("✔ MAPA prijatá, uložená ako received_map.net.xml")
    map_received = True

    return jsonify({"status": "ok", "bytes": len(xml_map)})


class FlaskThread(threading.Thread):
    """Flask server bežiaci v separátnom vlákne, aby sme ho vedeli vypnúť."""

    def __init__(self):
        super().__init__(daemon=True)
        self.srv = make_server("0.0.0.0", HTTP_PORT, app)
        self.ctx = app.app_context()
        self.ctx.push()

    def run(self):
        print(f"[HTTP] Server beží na porte {HTTP_PORT}, čakám na MAPU...")
        self.srv.serve_forever()

    def shutdown(self):
        print("[HTTP] Server sa ukončuje...")
        self.srv.shutdown()


# ======================================
#   UDP RX – prijem telemetrie od áut
# ======================================

def start_udp_server():
    global map_received

    dt = DigitalTwin(BROADCAST_IP, UDP_TX_PORT)

    # RX socket (telemetria)
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.bind((UDP_RX_IP, UDP_RX_PORT))

    print(f"[UDP-RX] Server beží na {UDP_RX_IP}:{UDP_RX_PORT}, prijímam správy...\n")

    while True:
        data, addr = rx.recvfrom(4096)
        recv_time_ms = time.time() * 1000

        try:
            msg = json.loads(data.decode("utf-8"))
        except Exception:
            print("⚠ CHYBA JSON")
            continue

        veh_id = msg.get("id", "UNKNOWN")
        send_time = msg.get("timestamp", recv_time_ms)
        latency = recv_time_ms - send_time

        speed = msg.get("speed", None)
        lat = msg.get("latitude", None)
        lon = msg.get("longitude", None)
        heading = msg.get("heading", None)
        lane_id = msg.get("laneId", None)
        lane_index = msg.get("laneIndex", None)
        lane_pos = msg.get("lanePos", None)
        leader_id = msg.get("leaderId", None)
        leader_gap = msg.get("leaderGap", None)


        dt.update_vehicle_state(
            veh_id=veh_id,
            timestamp=send_time,
            lat=lat,
            lon=lon,
            speed=speed,
            heading=heading,
            lane_id=lane_id,
            lane_index=lane_index,
            lane_pos=lane_pos,
            leader_id=leader_id,
            leader_gap=leader_gap
        )

        dt.compute_timestamp_diagnostics()
        dt.compute_headway()
        dt.compute_ttc()
        dt.compute_drac()
        dt.evaluate_all_risks()
        dt.debug_print_high_risk_vehicles()

        vehicle = dt.vehicles.get(veh_id)

        cmd = dt.choose_dt_command(vehicle)
        if cmd is not None:
            dt.send_slow_command(
                target_id=vehicle.veh_id,
                speed=cmd["speed"],
                duration_ms=cmd["duration_ms"]
            )
        lane_groups = dt.group_vehicles_by_lane()

        #dt.print_lane_groups()
        #dt.print_safety_metrics()
        #dt.debug_metrics_for_vehicle("veh13")
        #print(
        #    f"✔ RX od {addr} | id={veh_id} | latency={latency:.2f} ms "
        #    f"| speed={speed} | laneId={lane_id} | laneIndex={lane_index} | msg={msg}"
        #)

        


# ======================================
#                MAIN
# ======================================

if __name__ == "__main__":

    # 1) Spusti HTTP server
    flask_thread = FlaskThread()
    flask_thread.start()

    # 2) Čakaj, kým mapa nepríde
    print("[SERVER] Čakám na prijatie mapy...")
    while not map_received:
        time.sleep(0.1)

    # 3) Mapa prišla → vypni HTTP server
    flask_thread.shutdown()

    print("\n[SERVER] MAPA prijatá → prepínam na UDP režim.\n")

    # 4) Spusti UDP server (blokujúce)
    start_udp_server()
