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

        # Computed metrics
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
