import json
import socket
import time

from config import BROADCAST_IP, UDP_RX_IP, UDP_RX_PORT, UDP_TX_PORT
from digital_twin import DigitalTwin


def start_udp_server():
    dt = DigitalTwin(BROADCAST_IP, UDP_TX_PORT)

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

        speed = msg.get("speed")
        lat = msg.get("latitude")
        lon = msg.get("longitude")
        heading = msg.get("heading")
        lane_id = msg.get("laneId")
        lane_index = msg.get("laneIndex")
        lane_pos = msg.get("lanePos")
        leader_id = msg.get("leaderId")
        leader_gap = msg.get("leaderGap")
        edge_id = msg.get("edgeId")
        accel = msg.get("accel")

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
            leader_gap=leader_gap,
            edge_id=edge_id,
            accel=accel
        )

        dt.compute_timestamp_diagnostics()
        dt.compute_headway()
        dt.compute_ttc()
        dt.compute_drac()
        dt.evaluate_all_risks()

        vehicle = dt.vehicles.get(veh_id)
        dt.maybe_send_dt_command(vehicle)

        # Optional debug:
        # dt.debug_print_high_risk_vehicles()
        # dt.print_lane_groups()
        # dt.print_safety_metrics()
        # dt.debug_metrics_for_vehicle("veh13")
        # print(
        #     f"✔ RX od {addr} | id={veh_id} | latency={latency:.2f} ms "
        #     f"| speed={speed} | laneId={lane_id} | laneIndex={lane_index} | msg={msg}"
        # )
