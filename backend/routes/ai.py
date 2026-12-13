"""AI endpoints (team contract): recommendations, assistant chat, before/after simulation.

All three use the cached /api/location-profile data of exactly the requested coordinate
(services.ai_adapter) and the existing ai/ algorithms. Without an LLM key the AI runs in
rule-based mode on the real data (generation_method = "rule_based"; is_mock only for sample data).
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any, Literal

import httpx
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, model_validator

from config import Settings, get_settings
from routes.environment import Latitude, Longitude
from schemas import Location, Meta
from services import ai_adapter
from services.http_client import UpstreamError, get_http_client

router = APIRouter(prefix="/api", tags=["ai"])
scenario_router = APIRouter(prefix="/api/v1/ai", tags=["ai"])

Mode = Literal["konut", "tarim", "belediye"]
PREDICT_HORIZON_STEPS = 6
SOURCE = "CityCo AI (ai/ modules) on backend location profile"


async def _context(latitude: float, longitude: float, mode: str, client, settings) -> dict[str, Any]:
    analyzer, predictor, recommendations, _ = ai_adapter.load_ai_modules()
    profile, from_cache = await ai_adapter.get_profile(latitude, longitude, client, settings)
    record = ai_adapter.to_ai_record(profile)
    analysis = analyzer.analyze_environment([record], source=SOURCE)
    analysis["location_data"] = record
    analysis["mode"] = mode
    series = ai_adapter.air_quality_series(profile, "pm25")
    trend = predictor.predict_series(series["history"] or [], horizon_days=PREDICT_HORIZON_STEPS) \
        if series["history"] else predictor.insufficient_data("no CAMS model history for this location")
    trend.update(series_kind=series["history_kind"], pollutant="pm25", unit="µg/m³",
                 note=("Short-term experimental trend from at most 24 h of model history; not a long-term or "
                       "validated forecast. Compare with cams_model_forecast."))
    trend["comparison_with_cams"] = _compare_with_cams(series, trend)
    return {"profile": profile, "from_cache": from_cache, "record": record, "analysis": analysis,
            "trend": trend, "series": series, "recommendations_module": recommendations,
            "reliability": ai_adapter.data_reliability(profile, record)}


def _direction(start: float, end: float) -> str:
    if start <= 0:
        return "stable"
    change = (end - start) / start
    return "increasing" if change > 0.05 else "decreasing" if change < -0.05 else "stable"


def _compare_with_cams(series: dict[str, Any], trend: dict[str, Any]) -> dict[str, Any] | None:
    """Experimental trend vs CAMS model forecast over the same horizon. CAMS has priority."""
    history, forecast = series["history"], series["forecast"]
    if trend.get("status") != "ok" or not history or not forecast:
        return None
    steps = trend.get("horizon_steps") or len(trend.get("forecasts") or [])
    cams = forecast[:steps]
    cams_dir = _direction(history[-1]["value"], sum(p["value"] for p in cams) / len(cams))
    trend_dir = trend.get("trend")
    conflict = trend_dir != cams_dir
    return {
        "cams_direction": cams_dir,
        "experimental_direction": trend_dir,
        "conflicts": conflict,
        "preferred_source": "cams_model_forecast",
        "note": ("Deneysel trend CAMS model tahminiyle çelişiyor; CAMS tahmini esas alınmalı, deneysel trend "
                 "kesin sonuç değildir." if conflict else
                 "Deneysel trend CAMS model tahminiyle aynı yönde; yine de yalnızca bilgi amaçlıdır."),
    }


OUT_OF_SCOPE_CHECKS = ("ndvi", "soil_ph", "soil_moisture_pct", "building_spacing_m")
HEALTH_NOTE = ("Kıyaslar gösterge niteliğindedir: anlık saatlik CAMS model değeri, farklı ortalama süreli (24 saat / "
               "8 saat) kılavuz değerleriyle karşılaştırılır. Kesin sağlık sınıflandırması değildir. AQI ölçeği: "
               "Avrupa AQI (0-20 iyi, 20-40 makul, 40-60 orta, 60-80 kötü, 80-100 çok kötü, >100 aşırı kötü).")


def _meta(profile: dict[str, Any], *, simulated: bool = False) -> dict[str, Any]:
    return Meta(source=SOURCE, is_mock=bool(profile["meta"]["is_mock"]), is_simulated=simulated).model_dump()


def _location(latitude: float, longitude: float, record: dict[str, Any]) -> dict[str, Any]:
    return Location(id=record["location_id"], name=record["location_name"], latitude=latitude,
                    longitude=longitude).model_dump()


def _zone(analysis: dict[str, Any]) -> dict[str, Any]:
    return (analysis.get("zones") or [{}])[0]


def _eco_risk(zone: dict[str, Any]) -> dict[str, Any]:
    return {"eco_risk_score": zone.get("eco_risk_score"), "risk_level": zone.get("risk_level"),
            "data_coverage": zone.get("eco_risk_data_coverage"),
            "missing_components": zone.get("eco_risk_missing_components"),
            "components": zone.get("eco_risk_components")}


# ------------------------------------------------------------------ recommendations


@router.get("/recommendations", summary="AI analysis, scores and recommendations for one coordinate")
async def get_recommendations(
    latitude: Latitude,
    longitude: Longitude,
    mode: Annotated[Mode, Query(description="konut | tarim | belediye")] = "konut",
    max_items: Annotated[int, Query(ge=1, le=10)] = 5,
    llm: Annotated[bool, Query(description="false: LLM çağrılmaz, kural tabanlı öneriler (ör. yalnızca EcoRisk için)")] = True,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    ctx = await _context(latitude, longitude, mode, client, settings)
    rec_mod = ctx["recommendations_module"]
    bundle = await asyncio.to_thread(
        rec_mod.generate_recommendations, ctx["analysis"], ctx["trend"], max_items, "auto", not llm, mode,
        bool(ctx["profile"]["meta"]["is_mock"]))
    zone = _zone(ctx["analysis"])
    return {
        "meta": _meta(ctx["profile"]),
        "location": _location(latitude, longitude, ctx["record"]),
        "mode": mode,
        "mode_focus": rec_mod.MODE_FOCUS[mode],
        "generation_method": bundle["generation_method"],
        "provider": bundle["provider"],
        "eco_risk": _eco_risk(zone),
        "health_checks": {k: v for k, v in (zone.get("health_checks") or {}).items() if k not in OUT_OF_SCOPE_CHECKS},
        "health_checks_note": HEALTH_NOTE,
        "solar_potential": (ctx["analysis"].get("solar_rankings") or [None])[0],
        "air_quality_trend": {"experimental_trend": ctx["trend"], "cams_model_forecast": ctx["series"]["forecast"]},
        "recommendations": bundle,
        "ai_input": ctx["record"],
        "data_reliability": ctx["reliability"],
        "details": {"profile_from_cache": ctx["from_cache"], "profile_cache_ttl_s": ai_adapter.PROFILE_CACHE_TTL_S,
                    "data_notes": rec_mod.DATA_RULES,
                    "score_type": ("EcoRisk ve konu puanları proje kapsamında geliştirilmiş sezgisel değerlendirme "
                                   "algoritmalarıdır; doğrulanmış sağlık veya risk modeli değildir."),
                    "is_simulated_meaning": ("meta.is_simulated=false: bu öneri çıktısı bir senaryo simülasyonu "
                                             "değildir. Girdiler arasında geometrik gölge simülasyonu bulunur "
                                             "(uses_simulated_inputs). /api/simulate çıktısı is_simulated=true."),
                    "uses_simulated_inputs": ctx["record"].get("shade_ratio") is not None,
                    "out_of_scope": ["toprak", "NDVI", "trafik", "sanayi"]},
    }


# ---------------------------------------------------------------------- assistant


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=4000)


class ChatRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    mode: Mode | None = Field(None, description="konut | tarim | belediye; omitted = inferred from the conversation")
    message: str = Field("", max_length=2000, description="Empty = opening summary")
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    preset: str | None = Field(None, max_length=40, description="Optional scenario preset id (available_presets)")
    budget_units: float = Field(100.0, gt=0, le=100000, description="Relative budget units for optimisation")


def _resolve_mode(requested: str | None, message: str, history: list[dict[str, str]], assistant) -> tuple[str, str]:
    if requested:
        return requested, "request"
    inferred = assistant.infer_mode(message, history)
    return (inferred, "inferred") if inferred else ("konut", "default")


def _chat_payload(ctx: dict[str, Any], assistant, rec_mod, *, message: str, history: list[dict[str, str]],
                  mode: str, preset: str | None, budget_units: float) -> dict[str, Any]:
    """Shared by /api/assistant/chat and /api/v1/ai/scenario: real location record, never sample data."""
    is_mock = bool(ctx["profile"]["meta"]["is_mock"])
    rule_recs = rec_mod.generate_recommendations(ctx["analysis"], ctx["trend"], 3, "auto", True, mode, is_mock)
    reply = assistant.ask_assistant(
        message, history, ctx["analysis"], ctx["trend"], rule_recs, "auto", False, mode, is_mock,
        records=[ctx["record"]], preset=preset, budget_units=budget_units,
        cams_forecast=ctx["series"]["forecast"] or None)
    reply.pop("recommendations_summary", None)
    return reply


@router.post("/assistant/chat", summary="AI assistant grounded in the selected location's data")
async def assistant_chat(
    body: ChatRequest,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    _, _, rec_mod, assistant = ai_adapter.load_ai_modules()
    history = [t.model_dump() for t in body.history]
    mode, mode_source = _resolve_mode(body.mode, body.message, history, assistant)
    ctx = await _context(body.latitude, body.longitude, mode, client, settings)
    reply = await asyncio.to_thread(_chat_payload, ctx, assistant, rec_mod, message=body.message, history=history,
                                    mode=mode, preset=body.preset, budget_units=body.budget_units)
    simulated = bool((reply.get("decision_support") or {}).get("what_if"))
    return {
        "meta": _meta(ctx["profile"], simulated=simulated),
        "location": _location(body.latitude, body.longitude, ctx["record"]),
        **reply,
        "mode": mode,
        "mode_source": mode_source,
        "data_reliability": ctx["reliability"],
        "details": {"profile_from_cache": ctx["from_cache"],
                    "scenario_note": ("chart_payload/decision_support yalnızca mesaj bir senaryo veya bütçe sorusu "
                                      "içerdiğinde dolar; senaryolar gerçek verileri değiştirmez.")},
    }


# ---------------------------------------------------------------------- scenario (natural language)


class ScenarioRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    prompt: str = Field("", max_length=2000, description="Natural-language scenario, e.g. '300 ağaç dikilirse'")
    preset: str | None = Field(None, max_length=40)
    mode: Mode | None = None
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)
    budget_units: float = Field(100.0, gt=0, le=100000)

    @model_validator(mode="after")
    def prompt_or_preset(self):
        if not self.prompt.strip() and not self.preset:
            raise ValueError("give a 'prompt' or a 'preset'")
        return self


@scenario_router.post("/scenario", summary="Natural-language intervention scenario on the selected location's real data")
async def ai_scenario(
    body: ScenarioRequest,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    _, _, rec_mod, assistant = ai_adapter.load_ai_modules()
    if body.preset and body.preset not in assistant.SCENARIO_PRESETS:
        raise _invalid(f"unknown preset '{body.preset}'; valid: {', '.join(assistant.SCENARIO_PRESETS)}")
    history = [t.model_dump() for t in body.history]
    mode, mode_source = _resolve_mode(body.mode, body.prompt, history, assistant)
    ctx = await _context(body.latitude, body.longitude, mode, client, settings)
    reply = await asyncio.to_thread(_chat_payload, ctx, assistant, rec_mod, message=body.prompt, history=history,
                                    mode=mode, preset=body.preset, budget_units=body.budget_units)
    ds = reply.get("decision_support")
    return {
        "meta": _meta(ctx["profile"], simulated=bool((ds or {}).get("what_if"))),
        "location": _location(body.latitude, body.longitude, ctx["record"]),
        **reply,
        "mode": mode,
        "mode_source": mode_source,
        "scenario_detected": ds is not None,
        "data_reliability": ctx["reliability"],
        "details": {
            "profile_from_cache": ctx["from_cache"],
            "relation_to_simulate": ("/api/simulate yalnızca açık değişken değişikliklerini (aqi, pm25, ...) alır; "
                                     "bu uç doğal dil veya preset'i ayrıştırır ve aynı EcoRisk formülünü kullanır."),
            "limitations": [
                "Ağaçlandırma, GES, trafik kapatma ve yeşil çatının yerel hava kalitesi etkisi hesaplanmaz (null).",
                "CO2 ve GES üretimi açık varsayımlara dayalı kaba tahminlerdir (assumptions).",
                "Senaryolar gerçek konum verilerini ve önbelleği değiştirmez.",
            ],
        },
    }


# ---------------------------------------------------------------------- simulate

# variable -> (unit, min, max, used by EcoRisk)
SIM_VARIABLES: dict[str, tuple[str, float, float, bool]] = {
    "aqi": ("European AQI", 0, 500, True),
    "pm25": ("µg/m³", 0, 1000, True),
    "no2": ("µg/m³", 0, 1000, True),
    "temperature_c": ("°C", -50, 60, True),
    "wind_speed_ms": ("m/s", 0, 60, True),
    "pm10": ("µg/m³", 0, 1000, False),
    "green_area_ratio_pct": ("%", 0, 100, False),
}


class ChangeSpec(BaseModel):
    delta: float | None = None
    value: float | None = None

    @model_validator(mode="after")
    def exactly_one(self):
        if (self.delta is None) == (self.value is None):
            raise ValueError("give exactly one of 'delta' or 'value'")
        return self


class SimulateRequest(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    mode: Mode = "konut"
    changes: dict[Literal["aqi", "pm25", "no2", "temperature_c", "wind_speed_ms", "pm10", "green_area_ratio_pct"],
                  ChangeSpec] = Field(..., min_length=1)


def _invalid(message: str) -> UpstreamError:
    return UpstreamError("EcoTwin Backend", message, status_code=422, code="invalid_parameters")


@router.post("/simulate", summary="Before/after EcoRisk comparison for user-defined changes")
async def simulate(
    body: SimulateRequest,
    client: httpx.AsyncClient = Depends(get_http_client),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    analyzer, _, _, _ = ai_adapter.load_ai_modules()
    from normalizer import evaluate_metric_health  # noqa: PLC0415 - ai/ on sys.path after load_ai_modules

    profile, _ = await ai_adapter.get_profile(body.latitude, body.longitude, client, settings)
    record = ai_adapter.to_ai_record(profile)
    simulated_values = dict(record)  # copy: backend data and cache stay unchanged
    changes = []
    for var, spec in body.changes.items():
        unit, low, high, used = SIM_VARIABLES[var]
        before = record.get(var)
        if spec.delta is not None and before is None:
            raise _invalid(f"{var}: baseline value is unknown for this location; use 'value' instead of 'delta'")
        after = spec.value if spec.value is not None else before + spec.delta
        if not low <= after <= high:
            raise _invalid(f"{var}: simulated value {after} outside the valid range {low}..{high} {unit}")
        simulated_values[var] = after
        changes.append({"variable": var, "unit": unit, "baseline": before, "simulated": round(after, 4),
                        "change_type": "delta" if spec.delta is not None else "value",
                        "affects_eco_risk": used,
                        "health_check_before": evaluate_metric_health(var, before),
                        "health_check_after": evaluate_metric_health(var, after)})

    def risk(values):
        return analyzer.compute_eco_risk(values["aqi"], values["pm25"], values["no2"], values["temperature_c"],
                                         values["wind_speed_ms"])

    base, sim = risk(record), risk(simulated_values)
    inputs = ("aqi", "pm25", "no2", "temperature_c", "wind_speed_ms")
    delta = (None if base["eco_risk_score"] is None or sim["eco_risk_score"] is None
             else round(sim["eco_risk_score"] - base["eco_risk_score"], 2))
    return {
        "meta": Meta(source="CityCo AI EcoRisk scenario (ai/analyzer.py) on backend location profile",
                     is_mock=bool(profile["meta"]["is_mock"]), is_simulated=True).model_dump(),
        "location": _location(body.latitude, body.longitude, record),
        "mode": body.mode,
        "baseline": {"inputs": {k: record.get(k) for k in inputs}, **base},
        "simulated": {"inputs": {k: simulated_values.get(k) for k in inputs}, **sim},
        "changes": changes,
        "eco_risk_score_change": delta,
        "assumptions": [
            "Only the listed variables change; every other input keeps its current backend value.",
            "EcoRisk is recomputed with the unchanged ai/analyzer.py formula and weights.",
            "Baseline values are current CAMS / Open-Meteo model values for this coordinate.",
        ],
        "limitations": [
            "Variables not used by EcoRisk (pm10, green_area_ratio_pct) change only their health check; no "
            "effect on AQI, temperature or wind is assumed (no validated coefficients).",
            "This is a what-if scenario, not a prediction of what an intervention would achieve.",
            "If EcoRisk inputs are missing, the score may be null (see missing_components).",
        ],
    }
