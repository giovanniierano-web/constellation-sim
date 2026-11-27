from fastapi.testclient import TestClient
from api.main import app
from simulator.models import Satellite

client = TestClient(app)

SAMPLE_TLE_1 = "1 40130U 14048A   26100.50000000  .00000000  00000-0  00000-0 0    05"
SAMPLE_TLE_2 = "2 40130  55.0000 120.0000 0001000   0.0000   0.0000 15.00000000    05"


def _fake_fetch_satellites(limit: int = 5):
    return [
        Satellite(
            sat_id="GALILEO-API-TEST",
            tle_line1=SAMPLE_TLE_1,
            tle_line2=SAMPLE_TLE_2,
        )
        for _ in range(min(limit, 2))
    ]


def test_read_root():
    response = client.get("/")
    assert response.status_code == 200
    assert "Galileo Constellation Simulator" in response.text


def test_run_simulation(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "simulator.simulator.GalileoClient.fetch_galileo_satellites",
        staticmethod(_fake_fetch_satellites),
    )
    chart_file = tmp_path / "mission_schedule.png"
    monkeypatch.setattr(
        "api.main.ScheduleVisualizer.plot_schedule",
        staticmethod(lambda schedule, filename="mission_schedule.png": str(chart_file)),
    )

    response = client.post("/simulate")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "success"
    assert "scheduled_contacts_count" in data
    assert "schedule" in data
    assert isinstance(data["schedule"], list)
    assert data["scheduled_contacts_count"] == len(data["schedule"])

    if data["scheduled_contacts_count"] > 0:
        first_contact = data["schedule"][0]
        assert "sat_id" in first_contact
        assert "station_name" in first_contact
        assert "start_time" in first_contact
        assert "end_time" in first_contact
        assert "priority" in first_contact