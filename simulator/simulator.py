from datetime import datetime, timedelta, timezone
from sgp4.api import Satrec
from simulator.galileo_client import GalileoClient
from simulator.models import GroundStation, ContactRequest
from simulator.config_loader import ConfigLoader
from simulator.geometry import OrbitalGeometry


class MissionSimulator:
    AVAILABLE_STATIONS = {
        "Station_North": GroundStation(name="Station_North", lat=48.1351, lon=11.5820),
        "Station_South": GroundStation(name="Station_South", lat=-35.2809, lon=149.1300),
    }

    def __init__(
        self,
        config_path: str = "config.json",
        hours: int | None = None,
        min_elevation: float | None = None,
    ):
        self.config = ConfigLoader.load_config(config_path)

        cfg_hours = hours if hours is not None else self.config.get("hours", 24)
        cfg_min_elevation = (
            min_elevation if min_elevation is not None else self.config.get("min_elevation", 45.0)
        )

        self.hours = max(1, int(cfg_hours))
        self.min_elevation = float(cfg_min_elevation)

        satellite_limit = self.config.get("satellite_limit", 5)
        station_names = self.config.get("stations", ["Station_North", "Station_South"])

        self.satellites = GalileoClient.fetch_galileo_satellites(limit=satellite_limit)
        self.ground_stations = [
            self.AVAILABLE_STATIONS[name]
            for name in station_names
            if name in self.AVAILABLE_STATIONS
        ]
        if not self.ground_stations:
            raise ValueError("No valid ground stations configured.")

    def run_default_scenario(self) -> list[ContactRequest]:
        scan_start = datetime.now(timezone.utc).replace(
            tzinfo=None, minute=0, second=0, microsecond=0
        )
        scan_end = scan_start + timedelta(hours=self.hours)
        schedule: list[ContactRequest] = []

        for sat_idx, sat in enumerate(self.satellites):
            satrec = Satrec.twoline2rv(sat.tle_line1, sat.tle_line2)

            for station_idx, station in enumerate(self.ground_stations):
                passes = OrbitalGeometry.find_passes(
                    satrec,
                    scan_start,
                    scan_end,
                    station.lat,
                    station.lon,
                    min_elevation=self.min_elevation,
                )

                for pass_idx, (aos, los) in enumerate(passes):
                    if los <= aos:
                        continue
                    priority = ((sat_idx + station_idx + pass_idx) % 5) + 1
                    schedule.append(
                        ContactRequest(
                            sat_id=sat.sat_id,
                            station_name=station.name,
                            start_time=aos,
                            end_time=los,
                            priority=priority,
                        )
                    )

        schedule.sort(key=lambda contact: contact.start_time)
        return schedule