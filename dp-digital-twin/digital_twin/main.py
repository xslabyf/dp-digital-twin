import time

from http_server import FlaskThread, map_received_event
from udp_server import start_udp_server


def main():
    flask_thread = FlaskThread()
    flask_thread.start()

    print("[SERVER] Čakám na prijatie mapy...")
    while not map_received_event.is_set():
        time.sleep(0.1)

    flask_thread.shutdown()

    print("\n[SERVER] MAPA prijatá → prepínam na UDP režim.\n")
    start_udp_server()


if __name__ == "__main__":
    main()
