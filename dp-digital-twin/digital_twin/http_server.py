import threading

from flask import Flask, jsonify, request
from werkzeug.serving import make_server

from config import HTTP_PORT

app = Flask(__name__)
map_received_event = threading.Event()


@app.route("/upload_map", methods=["POST"])
def upload_map():
    xml_map = request.data.decode("utf-8")

    with open("received_map.net.xml", "w", encoding="utf-8") as f:
        f.write(xml_map)

    print("✔ MAPA prijatá, uložená ako received_map.net.xml")
    map_received_event.set()

    return jsonify({"status": "ok", "bytes": len(xml_map)})


class FlaskThread(threading.Thread):
    """Flask server running in a separate thread so it can be shut down cleanly."""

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
