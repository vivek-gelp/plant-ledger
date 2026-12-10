"""Contract tests: fail if the forecasting product's response shape drifts from docs/contracts/forecast.md."""
import copy
import http.server
import json
import threading
from pathlib import Path

import forecast_api
import pytest

SAMPLE = json.loads((Path(__file__).with_name("sample_response.json")).read_text())
CAP_KW = 50_000


def test_sample_response_meets_the_contract():
    f = forecast_api.parse(SAMPLE, CAP_KW)
    assert len(f) == 96 and f.index[0].hour == 0 and str(f.index.tz) == "Asia/Kolkata"
    assert f["p50_mw"].max() > 30 and f.attrs["model_version"] == "sample-0"


@pytest.mark.parametrize("break_it, message", [
    (lambda p: p.update(contract="plant-forecast/v2"), "contract"),
    (lambda p: p["blocks"].pop(40), "95 blocks"),
    (lambda p: p["blocks"][50].update(p10_mw=99.0), "p10 <= p50"),
    (lambda p: p["blocks"][50].update(p90_mw=80.0), "p90"),
    (lambda p: p["blocks"][3].update(block=7), "block numbers"),
    (lambda p: p.update(issue_time="2026-05-27T10:00:00+05:30"), "not a forecast"),
    (lambda p: p["blocks"][0].update(start="2026-05-26T18:30:00+00:00"), "+05:30"),
])
def test_drift_is_caught(break_it, message):
    p = copy.deepcopy(SAMPLE)
    break_it(p)
    with pytest.raises(forecast_api.ForecastContractError, match=message.replace("+", r"\+")):
        forecast_api.parse(p, CAP_KW)


def test_fetch_calls_the_api_with_the_token(plant_data):
    seen = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen["path"], seen["auth"] = self.path, self.headers.get("Authorization")
            body = json.dumps(SAMPLE).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        f = forecast_api.fetch(plant_data.plant, "2026-05-27", "2026-05-27",
                               url=f"http://127.0.0.1:{srv.server_port}", token="t0k")
    finally:
        srv.shutdown()
    assert seen["auth"] == "Bearer t0k"
    assert seen["path"].startswith("/v1/plant-forecast?") and "start=2026-05-27" in seen["path"]
    assert len(f) == 96
