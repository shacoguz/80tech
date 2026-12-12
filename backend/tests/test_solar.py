"""Offline tests for GET /api/solar (Open-Meteo and PVGIS mocked; payload shapes from real responses)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from config import get_settings, settings as base_settings
from main import app
from services.http_client import get_http_client
from services.sun_position import sun_position

PVGIS_HOST = "re.jrc.ec.europa.eu"
KARABUK = {"latitude": 41.2049, "longitude": 32.6277}

# --------------------------------------------------------------- payload factories

_GHI_TODAY = [0, 0, 0, 0, 0, 0, 0, 0, 0, 22, 95, 183, 270, 333, 282, 92, 77, 32, 1, 0, 0, 0, 0, 0]


def open_meteo_solar(*, night=True, drop=()):
    times = [f"2026-12-12T{h:02d}:00" for h in range(24)] + [f"2026-12-13T{h:02d}:00" for h in range(24)]
    payload = {
        "latitude": 41.196407, "longitude": 32.67764, "utc_offset_seconds": 10800,
        "timezone": "Europe/Istanbul", "elevation": 315.0,
        "current": {
            "time": "2026-12-12T20:30" if night else "2026-12-12T12:00", "interval": 900,
            "shortwave_radiation_instant": 0.0 if night else 301.5,
            "direct_radiation_instant": 0.0 if night else 120.0,
            "diffuse_radiation_instant": 0.0 if night else 181.5,
            "direct_normal_irradiance_instant": 0.0 if night else 290.0,
            "cloud_cover": 100, "is_day": 0 if night else 1,
        },
        "hourly": {
            "time": times,
            "shortwave_radiation": _GHI_TODAY + [0.0] * 24,
            "direct_radiation": [0.0] * 48,
            "diffuse_radiation": _GHI_TODAY + [0.0] * 24,
            "cloud_cover": [100] * 48,
            "sunshine_duration": [0.0] * 12 + [1800.0] + [0.0] * 35,
        },
        "daily": {
            "time": ["2026-12-12", "2026-12-13"],
            "shortwave_radiation_sum": [4.99, 1.98],      # MJ/m²
            "sunshine_duration": [9468.0, 0.0],           # s
            "daylight_duration": [33300.0, 33240.0],      # s
            "sunrise": ["2026-12-12T08:05", "2026-12-13T08:06"],
            "sunset": ["2026-12-12T17:20", "2026-12-13T17:20"],
            "cloud_cover_mean": [100, 98],
        },
    }
    for block, key in drop:
        payload[block].pop(key, None)
    return payload


def mrcalc(years=(2005, 2006), incomplete_year=None):
    rows = []
    for y in years:
        for m in range(1, 13):
            rows.append({"year": y, "month": m, "H(h)_m": 100.0 + m + (y - years[0]) * 10,
                         "Hb(n)_m": 80.0 + m, "Kd": 0.4})
    if incomplete_year:
        rows.append({"year": incomplete_year, "month": 1, "H(h)_m": 999.0, "Hb(n)_m": 1.0, "Kd": 0.9})
    return {
        "inputs": {"location": {"latitude": 41.2049, "longitude": 32.6277, "elevation": 311.0},
                   "meteo_data": {"radiation_db": "PVGIS-SARAH3", "meteo_db": "ERA5", "year_min": years[0],
                                  "year_max": years[-1], "use_horizon": True, "horizon_db": None,
                                  "horizon_data": "DEM-calculated"}},
        "outputs": {"monthly": rows},
    }


def drcalc():
    rows = []
    for month in range(1, 13):
        for h in range(24):
            g = float(max(0, 300 - abs(h - 9) * 60)) if month == 12 else float(month)
            rows.append({"month": month, "time": f"{h:02d}:00", "G(i)": g, "Gb(i)": g / 2,
                         "Gd(i)": g / 2, "Gcs(i)": g * 1.5})
    return {
        "inputs": {"location": {"latitude": 41.2049, "longitude": 32.6277, "elevation": 311.0},
                   "meteo_data": {"radiation_db": "PVGIS-SARAH3", "meteo_db": "ERA5", "year_min": 2005,
                                  "year_max": 2023, "use_horizon": True, "horizon_db": "DEM-calculated"},
                   "time_format": "UTC"},
        "outputs": {"daily_profile": rows},
    }


_E_M = [64.72, 82.08, 107.06, 125.51, 135.36, 138.14, 159.99, 158.43, 132.97, 106.69, 86.2, 68.07]


def pvcalc(peak_power=1.0):
    k = peak_power
    return {
        "inputs": {
            "location": {"latitude": 41.2049, "longitude": 32.6277, "elevation": 311.0},
            "meteo_data": {"radiation_db": "PVGIS-SARAH3", "meteo_db": "ERA5", "year_min": 2005,
                           "year_max": 2023, "use_horizon": True, "horizon_db": "DEM-calculated"},
            "mounting_system": {"fixed": {"slope": {"value": 34, "optimal": True},
                                          "azimuth": {"value": 0, "optimal": True}, "type": "free-standing"}},
            "pv_module": {"technology": "c-Si", "peak_power": peak_power, "system_loss": 14.0},
        },
        "outputs": {
            "monthly": {"fixed": [{"month": m + 1, "E_d": round(_E_M[m] * k / 30, 2), "E_m": round(_E_M[m] * k, 2),
                                   "H(i)_d": 2.0, "H(i)_m": 60.0, "SD_m": 10.0 * k} for m in range(12)]},
            "totals": {"fixed": {"E_y": round(1365.22 * k, 2), "H(i)_y": 1762.16, "SD_y": round(47.69 * k, 2),
                                 "l_aoi": -2.63, "l_spec": "0.75", "l_tg": -8.18, "l_total": -22.53}},
        },
    }


class Upstream:
    """Routes mocked requests. Each spec: None (default payload), Exception, (status, json) or callable."""

    def __init__(self, *, weather=None, mr=None, dr=None, pv=None):
        self.specs = {"weather": weather, "MRcalc": mr, "DRcalc": dr, "PVcalc": pv}
        self.defaults = {
            "weather": lambda r: open_meteo_solar(),
            "MRcalc": lambda r: mrcalc(),
            "DRcalc": lambda r: drcalc(),
            "PVcalc": lambda r: pvcalc(float(r.url.params["peakpower"])),
        }
        self.requests: list[httpx.Request] = []

    def kind(self, request):
        if request.url.host == PVGIS_HOST:
            return request.url.path.rsplit("/", 1)[-1]
        return "weather"

    def __call__(self, request):
        self.requests.append(request)
        kind = self.kind(request)
        spec = self.specs[kind]
        if spec is None:
            return httpx.Response(200, json=self.defaults[kind](request))
        if isinstance(spec, Exception):
            raise spec
        if callable(spec):
            return spec(request)
        return httpx.Response(spec[0], json=spec[1])

    def calls(self, kind):
        return [r for r in self.requests if self.kind(r) == kind]


def client_for(upstream, **settings_changes) -> TestClient:
    async def override_client():
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as client:
            yield client

    patched = replace(base_settings, **settings_changes)
    app.dependency_overrides[get_http_client] = override_client
    app.dependency_overrides[get_settings] = lambda: patched
    return TestClient(app)


def get(upstream=None, **params):
    upstream = upstream or Upstream()
    return client_for(upstream).get("/api/solar", params={**KARABUK, **params})


# ------------------------------------------------------------- basic radiation analysis


def test_solar_basic_analysis_with_only_coordinates():
    upstream = Upstream()
    response = get(upstream)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"meta", "location", "solar", "solar_radiation", "pv_system", "details"}
    assert body["meta"]["is_mock"] is False and body["meta"]["is_simulated"] is False
    assert "Open-Meteo" in body["meta"]["source"] and "PVGIS" in body["meta"]["source"]
    # No PV requested -> no PVcalc call, contract solar fields null, pv_system null
    assert upstream.calls("PVcalc") == []
    assert body["pv_system"] is None
    assert all(v is None for v in body["solar"].values())
    assert body["details"]["field_status"]["solar.annual_generation_mwh"] == "requires_input"
    assert body["details"]["sources"]["pvgis_pv"]["status"] == "not_requested"
    sr = body["solar_radiation"]
    assert set(sr) == {"now", "sun", "today", "hourly_today", "daily", "long_term", "typical_day"}
    assert all(v is not None for v in sr.values())


def test_open_meteo_request_uses_instant_and_horizontal_variables():
    upstream = Upstream()
    get(upstream, days=3)
    params = upstream.calls("weather")[0].url.params
    assert "shortwave_radiation_instant" in params["current"]
    assert "direct_normal_irradiance_instant" in params["current"]
    assert "sunshine_duration" in params["daily"] and "daylight_duration" in params["daily"]
    assert params["forecast_days"] == "3"


def test_unit_conversions_mj_to_kwh_and_seconds_to_hours():
    sr = get().json()["solar_radiation"]
    assert sr["today"]["ghi_total_kwh_m2"] == pytest.approx(4.99 / 3.6, abs=0.001)
    assert sr["daily"]["ghi_total_kwh_m2"] == [pytest.approx(1.386, abs=0.001), pytest.approx(0.55, abs=0.001)]
    assert sr["today"]["sunshine_duration_h"] == pytest.approx(9468 / 3600, abs=0.01)
    assert sr["today"]["daylight_duration_h"] == pytest.approx(9.25, abs=0.01)
    assert sr["today"]["sunshine_to_daylight_ratio"] == pytest.approx(0.28, abs=0.01)
    assert sr["hourly_today"]["sunshine_duration_min"][12] == 30.0


def test_sunshine_and_daylight_are_separate_quantities():
    sr = get().json()["solar_radiation"]
    assert sr["daily"]["sunshine_duration_h"][1] == 0.0          # overcast day: no direct sun ...
    assert sr["daily"]["daylight_duration_h"][1] == pytest.approx(9.23, abs=0.01)  # ... but the sun is up


def test_hourly_profile_is_today_only_and_in_utc_and_local():
    hourly = get().json()["solar_radiation"]["hourly_today"]
    assert len(hourly["ghi_wm2"]) == 24
    assert hourly["time_local"][0] == "2026-12-12T00:00"
    assert hourly["time_utc"][0] == "2026-12-11T21:00:00Z"
    assert hourly["ghi_wm2"][13] == 333.0
    assert sum(hourly["ghi_wm2"]) / 1000 == pytest.approx(1.387, abs=0.001)  # Wh -> kWh, consistent with daily


def test_night_conditions():
    sr = get().json()["solar_radiation"]
    assert sr["now"]["is_day"] is False
    assert sr["now"]["ghi_wm2"] == 0.0 and sr["now"]["dni_wm2"] == 0.0
    assert sr["now"]["time_utc"] == "2026-12-12T17:30:00Z"


def test_day_conditions_instantaneous_components():
    now = get(Upstream(weather=(200, open_meteo_solar(night=False)))).json()["solar_radiation"]["now"]
    assert now["is_day"] is True
    assert now["ghi_wm2"] == 301.5
    assert now["direct_horizontal_wm2"] + now["diffuse_horizontal_wm2"] == pytest.approx(now["ghi_wm2"])


def test_long_term_monthly_average_and_annual():
    lt = get(Upstream(mr=(200, mrcalc(years=(2005, 2006), incomplete_year=2007)))).json()["solar_radiation"]["long_term"]
    assert lt["period"] == "2005-2007"
    # mean of 2005 (100+m) and 2006 (110+m) = 105+m; incomplete 2007 Jan (999) also enters January mean
    assert lt["monthly"]["ghi_kwh_m2"][1] == pytest.approx(107.0)
    assert lt["monthly"]["ghi_kwh_m2"][0] == pytest.approx((101 + 111 + 999) / 3, abs=0.01)
    assert lt["annual_by_year"]["year"] == [2005, 2006]  # incomplete year excluded from annual totals
    assert lt["annual_by_year"]["ghi_kwh_m2"] == [1278.0, 1398.0]
    assert lt["annual_ghi_kwh_m2"] == pytest.approx(sum(lt["monthly"]["ghi_kwh_m2"]), abs=0.1)
    assert lt["daily_mean_ghi_kwh_m2"] == pytest.approx(lt["annual_ghi_kwh_m2"] / 365.25, abs=0.01)
    assert lt["monthly"]["ghi_daily_mean_kwh_m2"][3] == pytest.approx(109 / 30, abs=0.01)
    assert lt["monthly"]["diffuse_fraction"][5] == 0.4


def test_pvgis_climate_requests_are_horizontal():
    upstream = Upstream()
    get(upstream)
    mr = upstream.calls("MRcalc")[0].url.params
    dr = upstream.calls("DRcalc")[0].url.params
    assert mr["horirrad"] == "1" and "optrad" not in mr and "selectrad" not in mr
    assert dr["angle"] == "0" and dr["month"] == "0" and dr["global"] == "1"


def test_typical_day_profile_month_selection():
    td = get(profile_month=12).json()["solar_radiation"]["typical_day"]
    assert td["month"] == 12 and len(td["time_utc"]) == 24 and td["time_utc"][0] == "00:00"
    assert td["ghi_wm2"][9] == 300.0 and td["clear_sky_ghi_wm2"][9] == 450.0
    td6 = get(profile_month=6).json()["solar_radiation"]["typical_day"]
    assert td6["month"] == 6 and td6["ghi_wm2"][0] == 6.0


def test_typical_day_defaults_to_current_utc_month():
    td = get().json()["solar_radiation"]["typical_day"]
    assert td["month"] == datetime.now(timezone.utc).month


def test_sun_position_is_astronomical_and_present():
    sun = get().json()["solar_radiation"]["sun"]
    assert -90 <= sun["elevation_deg"] <= 90 and 0 <= sun["azimuth_deg"] < 360
    assert sun["is_above_horizon"] == (sun["elevation_deg"] > 0)
    assert sun["sunrise_local"] == "2026-12-12T08:05" and sun["sunset_local"] == "2026-12-12T17:20"


@pytest.mark.parametrize("moment,elevation,azimuth", [
    ("2026-06-21T09:50:00", 72.24, 179.0),   # summer solstice solar noon: 90 - 41.2 + 23.44
    ("2026-12-21T09:55:00", 25.37, 181.9),   # winter solstice solar noon: 90 - 41.2 - 23.44
])
def test_sun_position_solstice_noon(moment, elevation, azimuth):
    pos = sun_position(41.2049, 32.6277, datetime.fromisoformat(moment).replace(tzinfo=timezone.utc))
    assert pos["elevation_deg"] == pytest.approx(elevation, abs=0.1)
    assert pos["azimuth_deg"] == pytest.approx(azimuth, abs=1.0)


def test_sun_position_at_night_is_below_horizon():
    pos = sun_position(41.2049, 32.6277, datetime(2026, 12, 12, 21, 0, tzinfo=timezone.utc))
    assert pos["elevation_deg"] < -30


# --------------------------------------------------------------- missing data / failures


def test_missing_open_meteo_fields_become_null():
    payload = open_meteo_solar(drop=[("daily", "sunshine_duration"), ("current", "direct_normal_irradiance_instant"),
                                     ("hourly", "diffuse_radiation")])
    sr = get(Upstream(weather=(200, payload))).json()["solar_radiation"]
    assert sr["now"]["dni_wm2"] is None
    assert sr["today"]["sunshine_duration_h"] is None and sr["today"]["sunshine_to_daylight_ratio"] is None
    assert sr["hourly_today"]["diffuse_horizontal_wm2"] == [None] * 24
    assert sr["today"]["ghi_total_kwh_m2"] is not None


@pytest.mark.parametrize("failure,status", [
    (httpx.ReadTimeout("slow"), "timeout"),
    (httpx.ConnectError("down"), "error"),
    ((429, {"reason": "limit"}), "rate_limited"),
])
def test_open_meteo_failure_keeps_pvgis_and_astronomy(failure, status):
    body = get(Upstream(weather=failure)).json()
    sr = body["solar_radiation"]
    assert sr["now"] is None and sr["today"] is None and sr["daily"] is None
    assert sr["long_term"]["annual_ghi_kwh_m2"] is not None
    assert sr["typical_day"] is not None
    assert sr["sun"]["elevation_deg"] is not None and sr["sun"]["sunrise_local"] is None
    assert body["details"]["sources"]["open_meteo"]["status"] == status
    assert body["details"]["field_status"]["solar_radiation.now"] == "unavailable"


@pytest.mark.parametrize("failure,status", [
    (httpx.ReadTimeout("slow"), "timeout"),
    ((429, {"message": "Too Many Requests"}), "rate_limited"),
    ((529, {"message": "Site is overloaded"}), "error"),
    ((200, {"inputs": {}, "outputs": {}}), "error"),
])
def test_pvgis_climate_failure_keeps_open_meteo(failure, status):
    body = get(Upstream(mr=failure, dr=failure)).json()
    sr = body["solar_radiation"]
    assert sr["long_term"] is None and sr["typical_day"] is None
    assert sr["today"]["ghi_total_kwh_m2"] is not None
    assert body["details"]["sources"]["pvgis_climate"]["status"] == status
    assert body["meta"]["source"].startswith("Open-Meteo")


def test_location_over_sea_keeps_weather_data():
    sea = (400, {"message": "Location over the sea. Please, select another location", "status": 400})
    body = get(Upstream(mr=sea, dr=sea), latitude=42.3, longitude=33.5).json()
    src = body["details"]["sources"]
    assert src["pvgis_climate"]["status"] == "location_not_supported"
    assert "sea" in src["pvgis_climate"]["message"]
    assert body["solar_radiation"]["today"] is not None


def test_all_radiation_sources_failing_is_an_error():
    down = httpx.ConnectError("down")
    response = get(Upstream(weather=down, mr=down, dr=down))
    assert response.status_code == 502
    assert set(response.json()["error"]["details"]) == {"open_meteo", "pvgis_climate", "pvgis_typical_day"}


def test_results_are_cached():
    upstream = Upstream()
    client = client_for(upstream)
    client.get("/api/solar", params=KARABUK)
    second = client.get("/api/solar", params={**KARABUK, "profile_month": 3}).json()
    assert len(upstream.calls("weather")) == 1
    assert len(upstream.calls("MRcalc")) == 1
    assert len(upstream.calls("DRcalc")) == 1  # all months fetched once, month selected locally
    assert second["details"]["sources"]["pvgis_typical_day"]["from_cache"] is True


@pytest.mark.parametrize("params", [
    {"latitude": 91}, {"longitude": 181}, {"days": 0}, {"days": 17},
    {"profile_month": 0}, {"profile_month": 13},
    {"peak_power_kwp": 0}, {"tilt_deg": 95}, {"azimuth_deg": 200}, {"system_loss_pct": 120},
    {"mounting": "roof"}, {"technology": "perovskite"}, {"emission_factor_t_per_mwh": 5},
])
def test_invalid_parameters(params):
    upstream = Upstream()
    response = get(upstream, **params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_parameters"
    assert upstream.requests == []


# ---------------------------------------------------------------- optional PV estimate


def test_pv_estimate_only_with_capacity():
    upstream = Upstream()
    body = get(upstream, peak_power_kwp=5).json()
    assert len(upstream.calls("PVcalc")) == 1
    solar = body["solar"]
    assert solar["estimated_capacity_kwp"] == 5
    assert solar["annual_generation_mwh"] == pytest.approx(6.826, abs=0.001)
    assert solar["annual_co2_offset_tons"] == pytest.approx(6.826 * 0.6345, abs=0.001)
    assert solar["suitable_rooftop_m2"] is None
    pv = body["pv_system"]
    assert pv["potential"]["specific_yield_kwh_per_kwp"] == pytest.approx(1365.22, abs=0.01)
    assert pv["potential"]["losses_pct"]["spectral"] == 0.75
    assert pv["monthly"]["month"] == list(range(1, 13))
    assert pv["emission_factor"]["value_t_per_mwh"] == 0.6345 and pv["emission_factor"]["is_default"] is True
    assert body["details"]["sources"]["pvgis_pv"]["status"] == "ok"
    # tilted-plane irradiation only inside pv_system; horizontal climate unchanged
    assert body["solar_radiation"]["long_term"]["annual_ghi_kwh_m2"] is not None


@pytest.mark.parametrize("query,expected", [
    ({"tilt_deg": 30, "azimuth_deg": -45}, {"angle": "30.0", "aspect": "-45.0"}),
    ({"tilt_deg": 20}, {"angle": "20.0", "aspect": "0"}),
    ({"azimuth_deg": 90}, {"aspect": "90.0", "optimalinclination": "1"}),
    ({}, {"optimalangles": "1"}),
])
def test_pv_orientation_parameters(query, expected):
    upstream = Upstream()
    assert get(upstream, peak_power_kwp=2, **query).status_code == 200
    params = upstream.calls("PVcalc")[0].url.params
    for key, value in expected.items():
        assert params[key] == value


def test_pv_parameters_without_capacity_are_ignored_with_note():
    upstream = Upstream()
    body = get(upstream, tilt_deg=30, emission_factor_t_per_mwh=0.5).json()
    assert upstream.calls("PVcalc") == []
    assert any("ignored" in note for note in body["details"]["notes"])


def test_pv_custom_options_and_emission_factor():
    upstream = Upstream()
    body = get(upstream, peak_power_kwp=10, system_loss_pct=10, mounting="building", technology="CdTe",
               emission_factor_t_per_mwh=0.474).json()
    params = upstream.calls("PVcalc")[0].url.params
    assert params["loss"] == "10.0" and params["mountingplace"] == "building" and params["pvtechchoice"] == "CdTe"
    assert body["pv_system"]["emission_factor"] == {"value_t_per_mwh": 0.474, "source": "user input",
                                                     "url": None, "is_default": False}
    assert body["solar"]["annual_co2_offset_tons"] == pytest.approx(13.652 * 0.474, abs=0.001)


def test_pv_failure_keeps_radiation_analysis():
    body = get(Upstream(pv=httpx.ReadTimeout("slow")), peak_power_kwp=5).json()
    assert body["pv_system"] is None
    assert all(v is None for v in body["solar"].values())
    assert body["details"]["field_status"]["solar.annual_generation_mwh"] == "unavailable"
    assert body["details"]["sources"]["pvgis_pv"]["status"] == "timeout"
    assert body["solar_radiation"]["today"] is not None


def test_pv_uses_longer_pvgis_timeout():
    upstream = Upstream()
    client_for(upstream, pvgis_timeout_s=33.0).get("/api/solar", params={**KARABUK, "peak_power_kwp": 1})
    assert upstream.calls("PVcalc")[0].extensions["timeout"]["read"] == 33.0


def test_environment_does_not_call_pvgis():
    from tests.samples import AQ_HOST, SAMPLE_OPEN_METEO_AQ
    from tests.test_api import SAMPLE_OPEN_METEO

    def handler(request):
        if request.url.host == PVGIS_HOST:
            raise AssertionError("/api/environment must not call PVGIS")
        return httpx.Response(200, json=SAMPLE_OPEN_METEO_AQ if request.url.host == AQ_HOST else SAMPLE_OPEN_METEO)

    body = client_for(handler).get("/api/environment", params=KARABUK).json()
    assert all(v is None for v in body["solar"].values())
    assert body["details"]["field_status"]["solar.annual_generation_mwh"] == "requires_input"
