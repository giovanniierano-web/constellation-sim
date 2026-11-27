from datetime import datetime, timedelta
from sgp4.api import Satrec
from simulator.geometry import OrbitalGeometry
from simulator.models import Satellite
from simulator.simulator import MissionSimulator


SAMPLE_TLE_1 = "1 40130U 14048A   26100.50000000  .00000000  00000-0  00000-0 0    05"
SAMPLE_TLE_2 = "2 40130  55.0000 120.0000 0001000   0.0000   0.0000 15.00000000    05"


def _fake_fetch_satellites(limit: int = 5):
    return [
        Satellite(
            sat_id=f"GALILEO-TEST-{i + 1}",
            tle_line1=SAMPLE_TLE_1,
            tle_line2=SAMPLE_TLE_2,
        )
        for i in range(limit)
    ]


def test_simulator_initialization_with_mock(monkeypatch):
    monkeypatch.setattr(
        "simulator.simulator.GalileoClient.fetch_galileo_satellites",
        staticmethod(_fake_fetch_satellites),
    )
    sim = MissionSimulator(min_elevation=0.0)
    assert len(sim.satellites) > 0
    assert len(sim.ground_stations) > 0
    assert sim.satellites[0].tle_line1.startswith("1 ")
    assert sim.satellites[0].tle_line2.startswith("2 ")


def test_run_scenario_returns_sorted_valid_contacts(monkeypatch):
    monkeypatch.setattr(
        "simulator.simulator.GalileoClient.fetch_galileo_satellites",
        staticmethod(_fake_fetch_satellites),
    )
    sim = MissionSimulator(hours=24, min_elevation=0.0)
    schedule = sim.run_default_scenario()

    assert isinstance(schedule, list)
    for idx, contact in enumerate(schedule):
        assert contact.end_time > contact.start_time
        assert 1 <= contact.priority <= 5
        if idx > 0:
            assert contact.start_time >= schedule[idx - 1].start_time


def test_find_passes_invalid_window():
    satrec = Satrec.twoline2rv(SAMPLE_TLE_1, SAMPLE_TLE_2)
    now = datetime(2026, 11, 27, 0, 0, 0)
    passes = OrbitalGeometry.find_passes(
        satrec=satrec,
        start_scan=now,
        end_scan=now - timedelta(hours=1),
        station_lat=48.1351,
        station_lon=11.5820,
    )
    assert passes == []