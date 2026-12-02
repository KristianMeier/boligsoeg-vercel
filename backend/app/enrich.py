"""Claude-berigelse: vurdering pr. bolig og samlet sammenligning (tool use -> Pydantic)."""

from __future__ import annotations

import json
from typing import Any

import anthropic
from pydantic import BaseModel, ValidationError, field_validator

from .config import get_settings

SYSTEM_HOME = (
    "Du er en erfaren, nøgtern dansk boligrådgiver. Du får strukturerede data og mæglerens beskrivelse "
    "af én bolig. Svar på dansk. Vær konkret og kort. Opfind aldrig fakta, der ikke står i data. "
    "Skeln mellem fakta fra data og din vurdering."
)
SYSTEM_COMPARE = (
    "Du er en erfaren, nøgtern dansk boligrådgiver for et par, der skal vælge mellem flere boliger. "
    "Svar på dansk. Vær konkret og kort. Opfind aldrig fakta, der ikke står i data."
)
PROMPT_COMPARE = (
    "Sammenlign disse boliger. Hvilke parametre er relevante for et par, der skal vælge mellem dem? "
    "Find de vigtigste forskelle: pris, m²-pris, plads, grund, stand/alder, energimærke, driftsudgifter, "
    "forhandlingsrum (liggetid og prisfald), afstand til S-tog/letbane og skole. Skriv én overskrift, "
    "der er selve konklusionen, og én observation pr. bolig. Brug home_id fra data."
)


class EnrichError(Exception):
    pass


class HomeAI(BaseModel):
    summary: str
    highlights: list[str]
    concerns: list[str]
    questions_for_viewing: list[str]

    @field_validator("highlights", "concerns", mode="before")
    @classmethod
    def _max4(cls, v: list[str]) -> list[str]:
        return [str(i) for i in v][:4]

    @field_validator("questions_for_viewing", mode="before")
    @classmethod
    def _max5(cls, v: list[str]) -> list[str]:
        return [str(i) for i in v][:5]


class Observation(BaseModel):
    home_id: int
    title: str
    body: str


class ComparisonAI(BaseModel):
    headline: str
    observations: list[Observation]


HOME_FIELDS = (
    "address postal_code city property_type price original_price price_drop_pct housing_area weighted_area "
    "lot_area rooms toilets year_built energy_label monthly_expense down_payment public_valuation "
    "days_on_market realtor open_house nearest_school nearest_school_m price_per_m2 price_to_valuation "
    "nearest_stog nearest_stog_km nearest_letbane nearest_letbane_km"
).split()


def home_facts(home: Any) -> dict[str, Any]:
    return {k: getattr(home, k) for k in HOME_FIELDS if getattr(home, k, None) is not None}


def _client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    if not key:
        raise EnrichError("ANTHROPIC_API_KEY mangler på serveren.")
    return anthropic.Anthropic(api_key=key, timeout=60.0, max_retries=2)


def _call_tool(system: str, user: str, name: str, schema: type[BaseModel], desc: str) -> Any:
    try:
        msg = _client().messages.create(
            model=get_settings().claude_model,
            max_tokens=3000,
            system=system,
            tools=[{"name": name, "description": desc, "input_schema": schema.model_json_schema()}],
            tool_choice={"type": "tool", "name": name},
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.APIError as exc:
        raise EnrichError(f"Claude-kaldet fejlede: {exc}") from exc
    for block in msg.content:
        if block.type == "tool_use" and block.name == name:
            try:
                return schema.model_validate(block.input)
            except ValidationError as exc:
                raise EnrichError(f"Ugyldigt svar fra Claude: {exc}") from exc
    raise EnrichError("Claude returnerede ikke struktureret svar.")


def enrich_home(home: Any, description: str | None = None, area_stats: str | None = None) -> HomeAI:
    payload = {
        "data": home_facts(home),
        "maeglers_beskrivelse": (description or "")[:6000] or None,
        "omraadestatistik": area_stats,
    }
    user = "Vurdér denne bolig.\n\n" + json.dumps(payload, ensure_ascii=False, default=str)
    return _call_tool(SYSTEM_HOME, user, "gem_vurdering", HomeAI, "Gem vurderingen af boligen.")


def compare_homes(homes: list[Any]) -> ComparisonAI:
    data = [{"home_id": h.id, "bolig": home_facts(h)} for h in homes]
    user = PROMPT_COMPARE + "\n\n" + json.dumps(data, ensure_ascii=False, default=str)
    result = _call_tool(SYSTEM_COMPARE, user, "gem_sammenligning", ComparisonAI, "Gem sammenligningen.")
    valid = {h.id for h in homes}
    result.observations = [o for o in result.observations if o.home_id in valid]
    return result
