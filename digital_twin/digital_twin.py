import json
import socket
import time

from config import (
    BROADCAST_IP,
    COMMAND_COOLDOWN_S,
    CRITICAL_DESIRED_DECEL,
    HIGH_DESIRED_DECEL,
    LOOKAHEAD_MAX_AHEAD,
    LOOKAHEAD_MAX_DISTANCE_M,
)
from vehicle import Vehicle


class DigitalTwin:
    def __init__(self, broadcast_ip=BROADCAST_IP, udp_tx_port=5006):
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

        if t == "CRITICAL" or d == "CRITICAL":
            vehicle.overall_risk = "CRITICAL"
            return "CRITICAL"

        if t == "HIGH" and d == "HIGH":
            vehicle.overall_risk = "CRITICAL"
            return "CRITICAL"

        if t == "HIGH" or d == "HIGH":
            vehicle.overall_risk = "HIGH"
            return "HIGH"

        if t == "MEDIUM" and d == "MEDIUM":
            vehicle.overall_risk = "HIGH"
            return "HIGH"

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

        if vehicle.overall_risk not in ["LOW", "MEDIUM", "HIGH", "CRITICAL"]:
            return False

        if not vehicle.leader_id:
            return False

        if vehicle.pair_age_diff_ms is None:
            return False

        if vehicle.pair_age_diff_ms > 300:
            return False

        return True

    def compute_slowdown_duration_ms(self, current_speed, target_speed, desired_decel):
        try:
            v_cur = float(current_speed)
            v_tgt = float(target_speed)
            a = float(desired_decel)
        except Exception:
            return None

        if a <= 0:
            return None

        dv = max(0.0, v_cur - v_tgt)
        duration_s = dv / a

        duration_s = max(0.5, min(duration_s, 8.0))
        return int(duration_s * 1000)

    def compute_accel(self, newer_speed, newer_ts, older_speed, older_ts):
        try:
            v_new = float(newer_speed)
            v_old = float(older_speed)
            t_new = float(newer_ts)
            t_old = float(older_ts)
        except Exception:
            return None

        dt_s = (t_new - t_old) / 1000.0
        if dt_s <= 0:
            return None

        return (v_new - v_old) / dt_s

    def get_latest_vehicle_accel(self, vehicle):
        if vehicle is None:
            return None

        if vehicle.prev_speed_1 is None or vehicle.prev_timestamp_1 is None:
            return None

        return self.compute_accel(
            newer_speed=vehicle.speed,
            newer_ts=vehicle.timestamp,
            older_speed=vehicle.prev_speed_1,
            older_ts=vehicle.prev_timestamp_1
        )

    def classify_leader_motion(self, leader):
        if leader is None:
            return "UNKNOWN"

        latest_accel = self.get_latest_vehicle_accel(leader)
        if latest_accel is None:
            return "UNKNOWN"

        if latest_accel <= -3.0:
            return "HARD_BRAKING"

        return "CONSTANT_SPEED"

    def get_vehicle_index_in_lane(self, vehicle, lane_vehicles):
        if vehicle is None:
            return None

        for i, other in enumerate(lane_vehicles):
            if other.veh_id == vehicle.veh_id:
                return i

        return None

    def get_vehicles_ahead_in_lane(self, vehicle, max_ahead=LOOKAHEAD_MAX_AHEAD,
                                   max_distance=LOOKAHEAD_MAX_DISTANCE_M):
        if vehicle is None:
            return []

        if vehicle.lane_id is None or vehicle.lane_pos is None:
            return []

        lane_groups = self.group_vehicles_by_lane()
        lane_vehicles = lane_groups.get(vehicle.lane_id, [])
        if not lane_vehicles:
            return []

        ego_index = self.get_vehicle_index_in_lane(vehicle, lane_vehicles)
        if ego_index is None:
            return []

        ahead = []

        for other in lane_vehicles[ego_index + 1:]:
            if other.lane_pos is None:
                continue

            try:
                distance_ahead = float(other.lane_pos) - float(vehicle.lane_pos)
            except Exception:
                continue

            if distance_ahead <= 0:
                continue

            if distance_ahead > max_distance:
                break

            ahead.append(other)

            if len(ahead) >= max_ahead:
                break

        return ahead

    def detect_lookahead_hazard(self, vehicle):
        if vehicle is None:
            return False

        ahead = self.get_vehicles_ahead_in_lane(vehicle)
        if not ahead:
            return False

        for other in ahead:
            if other.overall_risk in ["HIGH", "CRITICAL"]:
                return True

            motion = self.classify_leader_motion(other)
            if motion == "HARD_BRAKING":
                return True

        return False

    def choose_dt_command(self, vehicle):
        if vehicle is None:
            return None

        if not self.should_intervene(vehicle):
            return None

        leader = self.vehicles.get(vehicle.leader_id)
        if leader is None:
            return None

        try:
            _ego_speed = max(0.0, float(vehicle.speed))
            _leader_speed = max(0.0, float(leader.speed))
        except Exception:
            return None

        leader_motion = self.classify_leader_motion(leader)
        lookahead_hazard = self.detect_lookahead_hazard(vehicle)

        if vehicle.overall_risk == "CRITICAL":
            return {
                "cmd": "BRAKE",
                "accel": -CRITICAL_DESIRED_DECEL,
                "duration_ms": 700
            }

        if vehicle.overall_risk == "HIGH" and leader_motion == "HARD_BRAKING":
            return {
                "cmd": "BRAKE",
                "accel": -HIGH_DESIRED_DECEL,
                "duration_ms": 700
            }

        if lookahead_hazard:
            return {
                "cmd": "SET_CAP",
                "max_speed": 10.0
            }

        return None

    def maybe_send_dt_command(self, vehicle):
        if vehicle is None:
            return

        cmd = self.choose_dt_command(vehicle)
        if cmd is None:
            return

        now_s = time.time()
        last_time = self.last_command_time.get(vehicle.veh_id)

        if last_time is not None and (now_s - last_time) < COMMAND_COOLDOWN_S:
            return

        if cmd["cmd"] == "SET_CAP":
            print("Set_cap")
            self.send_set_cap_command(
                target_id=vehicle.veh_id,
                max_speed=cmd["max_speed"]
            )

        elif cmd["cmd"] == "SLOW":
            print("Slow")
            self.send_slow_command(
                target_id=vehicle.veh_id,
                speed=cmd["speed"],
                duration_ms=cmd["duration_ms"]
            )

        elif cmd["cmd"] == "BRAKE":
            print("Brake")
            self.send_brake_command(
                target_id=vehicle.veh_id,
                accel=cmd["accel"],
                duration_ms=cmd["duration_ms"]
            )

        self.last_command_time[vehicle.veh_id] = now_s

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

        return found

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

    def send_brake_command(self, target_id: str, accel: float, duration_ms: int):
        msg = {
            "targetId": target_id,
            "cmd": "BRAKE",
            "accel": float(accel),
            "durationMs": int(duration_ms),
            "serverTs": int(time.time() * 1000)
        }
        payload = json.dumps(msg).encode("utf-8")
        self.tx_sock.sendto(payload, (self.broadcast_ip, self.udp_tx_port))
        print(f"📣 [CMD] BRAKE -> {self.broadcast_ip}:{self.udp_tx_port} | {msg}")

    def send_set_cap_command(self, target_id: str, max_speed: float):
        msg = {
            "targetId": target_id,
            "cmd": "SET_CAP",
            "maxSpeed": float(max_speed),
            "serverTs": int(time.time() * 1000)
        }
        payload = json.dumps(msg).encode("utf-8")
        self.tx_sock.sendto(payload, (self.broadcast_ip, self.udp_tx_port))
        print(f"📣 [CMD] SET_CAP -> {self.broadcast_ip}:{self.udp_tx_port} | {msg}")
