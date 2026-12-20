"""Deterministic Python workflow nodes for policy review and sequential steps.

Demonstrates:
- Slide 12: Bounded retries (`MAX_HOTEL_RETRIES`) enforced in runtime code.
- Slide 13 & 17: Hybrid architecture — deterministic Python logic for numeric
  corporate policy validation (zero LLM tokens, 100% predictable).
- Slide 17: Sequential dependency (`fetch_weather_step` -> `suggest_transfer_step`).
- Slide 18: Structured session state preserved across selective retries.
"""

from __future__ import annotations

from typing import Any

from google.adk import Context

from .tools import get_weather, suggest_airport_transfer

MAX_HOTEL_NIGHTLY_PRICE = 4000
MAX_TOTAL_BUDGET = 10000
MAX_HOTEL_RETRIES = 3


def review_travel_policy(
    ctx: Context,
    node_input: dict[str, Any],
) -> dict[str, Any]:
    """Deterministically validate flight + hotel results against company policy.

    Notice: NO LLM call is made here! Numeric business rules belong in code.
    When hotel_price exceeds 4.000 TRY, routes ONLY back to `hotel_agent` via
    `ctx.route = "retry_hotel"` while keeping the valid flight in `ctx.state`.
    """
    flight = ctx.state.get("flight", {})
    hotel = ctx.state.get("hotel", {})

    flight_price = int(ctx.state.get("flight_price", flight.get("price", 0)))
    hotel_price = int(ctx.state.get("hotel_price", hotel.get("price", 0)))
    total_price = flight_price + hotel_price
    budget = int(ctx.state.get("budget", MAX_TOTAL_BUDGET))
    retry_count = int(ctx.state.get("retry_count", 0))
    rejected_hotels = list(ctx.state.get("rejected_hotels", []))

    # Ensure core state fields mirror Slide 18's exact schema
    ctx.state["destination"] = ctx.state.get("destination", "Istanbul")
    ctx.state["budget"] = budget
    ctx.state["flight_price"] = flight_price
    ctx.state["hotel_price"] = hotel_price
    ctx.state["total_price"] = total_price

    # 1. Check hidden corporate hotel nightly policy (<= 4.000 TRY)
    if hotel_price > MAX_HOTEL_NIGHTLY_PRICE:
        next_retry = retry_count + 1
        rejected_name = hotel.get("hotel", "Unknown Hotel")
        if rejected_name not in rejected_hotels:
            rejected_hotels.append(rejected_name)

        ctx.state["retry_count"] = next_retry
        ctx.state["rejected_hotels"] = rejected_hotels

        # Slide 12: Enforce max retry limit at runtime level (no infinite loops)
        if next_retry > MAX_HOTEL_RETRIES:
            ctx.state["status"] = "max_retries_exceeded"
            ctx.route = "max_retries_exceeded"
            return {
                "decision": "max_retries_exceeded",
                "reason": (
                    f"{MAX_HOTEL_RETRIES} denemeye rağmen {MAX_HOTEL_NIGHTLY_PRICE} TRY "
                    "altında uygun otel bulunamadı."
                ),
                "flight_price": flight_price,
                "last_hotel_price": hotel_price,
                "retry_count": next_retry,
            }

        ctx.state["status"] = "retry_hotel_search"
        ctx.route = "retry_hotel"
        excess = hotel_price - MAX_HOTEL_NIGHTLY_PRICE
        remaining_budget = min(MAX_HOTEL_NIGHTLY_PRICE, max(0, budget - flight_price))
        return {
            "decision": "retry_hotel",
            "policy_violation": (
                f"Şirket politikası ihlali: '{rejected_name}' gecelik {hotel_price} TRY "
                f"(şirket limiti olan {MAX_HOTEL_NIGHTLY_PRICE} TRY'yi {excess} TRY aşıyor)."
            ),
            "instruction_for_hotel_agent": (
                f"Uçuş ({flight_price} TRY) korundu; uçuşu tekrar arama. "
                f"Yalnızca `search_hotels` aracını şu parametrelerle tekrar çağır: "
                f"city='Istanbul', nights=1, max_price={remaining_budget}, "
                f"policy_enforced=True, exclude_hotels={rejected_hotels}."
            ),
            "flight_preserved": True,
            "flight_price": flight_price,
            "max_allowed_hotel_price": remaining_budget,
            "exclude_hotels": rejected_hotels,
            "retry_count": next_retry,
        }

    # 2. Check overall trip budget (<= 10.000 TRY)
    if total_price > budget:
        next_retry = retry_count + 1
        remaining_budget = min(MAX_HOTEL_NIGHTLY_PRICE, max(0, budget - flight_price))
        ctx.state["retry_count"] = next_retry

        if next_retry > MAX_HOTEL_RETRIES or remaining_budget <= 0:
            ctx.state["status"] = "budget_exceeded"
            ctx.route = "max_retries_exceeded"
            return {
                "decision": "max_retries_exceeded",
                "reason": (
                    f"Toplam maliyet ({total_price} TRY) seyahat bütçesini "
                    f"({budget} TRY) aşıyor."
                ),
                "flight_price": flight_price,
                "hotel_price": hotel_price,
                "total_price": total_price,
            }

        rejected_name = hotel.get("hotel", "Unknown Hotel")
        if rejected_name not in rejected_hotels:
            rejected_hotels.append(rejected_name)
        ctx.state["rejected_hotels"] = rejected_hotels
        ctx.state["status"] = "retry_hotel_search"
        ctx.route = "retry_hotel"
        return {
            "decision": "retry_hotel",
            "policy_violation": (
                f"Toplam bütçe aşımı: Uçuş ({flight_price} TRY) + Otel ({hotel_price} TRY) "
                f"= {total_price} TRY > {budget} TRY."
            ),
            "instruction_for_hotel_agent": (
                f"Yalnızca `search_hotels` aracını max_price={remaining_budget}, "
                f"policy_enforced=True, exclude_hotels={rejected_hotels} ile çağır."
            ),
            "retry_count": next_retry,
        }

    # 3. Compliant! Preserve state and proceed to sequential transfer + HITL approval
    ctx.state["status"] = "awaiting_approval"
    ctx.route = "approved"
    return {
        "decision": "approved",
        "destination": ctx.state["destination"],
        "flight": flight,
        "hotel": hotel,
        "flight_price": flight_price,
        "hotel_price": hotel_price,
        "total_price": total_price,
        "budget": budget,
        "retry_count": retry_count,
        "rejected_hotels": rejected_hotels,
        "flight_search_calls": ctx.state.get("flight_search_calls", 1),
        "hotel_search_calls": ctx.state.get("hotel_search_calls", 1),
        "status": "awaiting_approval",
    }


def fetch_weather_step(
    ctx: Context,
    node_input: dict[str, Any],
) -> dict[str, Any]:
    """Sequential Step 1 (Slide 17): Fetch destination weather before transfer advice."""
    city = str(ctx.state.get("destination", "Istanbul"))
    weather = get_weather(city=city, day="Salı")
    ctx.state["weather"] = weather
    return {
        "approved_plan": node_input,
        "weather": weather,
    }


def suggest_transfer_step(
    ctx: Context,
    node_input: dict[str, Any],
) -> dict[str, Any]:
    """Sequential Step 2 (Slide 17): Recommend airport transfer based on weather."""
    weather = node_input.get("weather", ctx.state.get("weather", {}))
    city = str(ctx.state.get("destination", "Istanbul"))
    transfer = suggest_airport_transfer(
        city=city,
        weather_condition=str(weather.get("condition", "clear")),
    )
    ctx.state["airport_transfer"] = transfer
    return {
        "approved_plan": node_input.get("approved_plan", {}),
        "weather": weather,
        "airport_transfer": transfer,
    }
