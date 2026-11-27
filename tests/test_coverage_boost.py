from datetime import datetime, timedelta
from fastapi.testclient import TestClient
import pytest
import requests

from api.main import app
from simulator.config_loader import ConfigLoader
from simulator.galileo_client import GalileoClient
from simulator.models import ContactRequest
from simulator.simulator import MissionSimulator
from simulator.visualizer import ScheduleVisualizer

client = TestClient(app)

SAMPLE_TLE_1 = "1 40130U 14048A   26100.50000000  .00000000  00000-0  00000-0 0    05"
SAMPLE_TLE_2 = "2 40130  55.0000 120.0000 0001000   0.0000   0.0000 15.00000000    05"


class _DummyResponse:
    def __init__(self, text: str, status_code: int = 200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def test_galileo_client_parses_tle_response(monkeypatch):
    sample_body = "\n".join([
        "GSAT0201 (GALILEO-FOC FM1)",
        SAMPLE_TLE_1,
        SAMPLE_TLE_2,
        "GSAT0202 (GALILEO-FOC FM2)",
        SAMPLE_TLE_1,
        SAMPLE_TLE_2,
    ])
    monkeypatch.setattr(
        "simulator.galileo_client.requests.get",
        lambda *args, **kwargs: _DummyResponse(sample_body),
    )

    sats = GalileoClient.fetch_galileo_satellites(limit=1)
    assert len(sats) == 1
    assert sats[0].sat_id == "GSAT0201 (GALILEO-FOC FM1)"


def test_galileo_client_falls_back_on_error(monkeypatch):
    def _raise_error(*args, **kwargs):
        raise requests.ConnectionError("Offline in test")

    monkeypatch.setattr("simulator.galileo_client.requests.get", _raise_error)

    sats = GalileoClient.fetch_galileo_satellites(limit=3)
    assert len(sats) == 1
    assert sats[0].sat_id == "GALILEO-FALLBACK"


def test_config_loader_missing_and_invalid_json(tmp_path):
    missing_cfg = ConfigLoader.load_config(str(tmp_path / "non_existent.json"))
    assert missing_cfg["satellite_limit"] == 5

    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    fallback_cfg = ConfigLoader.load_config(str(bad_file))
    assert fallback_cfg["stations"] == ["Station_North", "Station_South"]


def test_simulator_invalid_stations_raises(monkeypatch, tmp_path):
    bad_stations_cfg = tmp_path / "invalid_stations.json"
    bad_stations_cfg.write_text('{"stations": ["Invalid_Station"]}', encoding="utf-8")

    monkeypatch.setattr(
        "simulator.simulator.GalileoClient.fetch_galileo_satellites",
        staticmethod(lambda limit=5: []),
    )
    with pytest.raises(ValueError, match="No valid ground stations configured"):
        MissionSimulator(config_path=str(bad_stations_cfg))


def test_visualizer_empty_and_populated_schedule(tmp_path):
    empty_img = tmp_path / "empty.png"
    out_empty = ScheduleVisualizer.plot_schedule([], filename=str(empty_img))
    assert out_empty == str(empty_img)
    assert empty_img.exists()

    t0 = datetime(2026, 11, 27, 10, 0, 0)
    contacts = [
        ContactRequest(
            sat_id="SAT-1",
            station_name="Station_North",
            start_time=t0,
            end_time=t0 + timedelta(minutes=10),
            priority=1,
        ),
        {
            "sat_id": "SAT-2",
            "station_name": "Station_North",
            "start_time": (t0 + timedelta(minutes=5)).isoformat(),
            "end_time": (t0 + timedelta(minutes=15)).isoformat(),
            "priority": 2,
        },
    ]
    populated_img = tmp_path / "populated.png"
    out_pop = ScheduleVisualizer.plot_schedule(contacts, filename=str(populated_img))
    assert out_pop == str(populated_img)
    assert populated_img.exists()


def test_api_simulate_error_and_get_chart(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "simulator.simulator.GalileoClient.fetch_galileo_satellites",
        staticmethod(lambda limit=5: []),
    )

    # /simulate con configurazione senza stazioni valide deve restituire 400
    monkeypatch.setattr(
        "simulator.config_loader.ConfigLoader.load_config",
        staticmethod(lambda filepath="config.json": {"stations": ["Invalid_Station"]}),
    )
    err_resp = client.post("/simulate")
    assert err_resp.status_code == 400

    # Ripristina config valida e testa GET /chart
    monkeypatch.setattr(
        "simulator.config_loader.ConfigLoader.load_config",
        staticmethod(lambda filepath="config.json": {"satellite_limit": 1, "stations": ["Station_North"]}),
    )
    chart_resp = client.get("/chart")
    assert chart_resp.status_code == 200
    assert chart_resp.headers["content-type"] == "image/png"