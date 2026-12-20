"""Mock external tools for the DevFest Bursa Istanbul Business Trip demo.

Demonstrates:
- Slide 10 & 11: Typed Python functions with docstrings -> ADK tool schemas.
- Slide 18: Storing structured trip state in `ctx.state` so valid results
  (e.g., flights) are preserved when only hotel search retries.
- Slide 27: First hotel search returns 4.500 TRY (external provider ignores
  hidden corporate cap), second call with policy parameters returns 3.500 TRY.
- Slide 28: Production guardrails (Human-in-the-Loop, service-level policy
  enforcement, and idempotency keys for booking).
"""

from __future__ import annotations

from typing import Any

from google.adk import Context

CORPORATE_HOTEL_NIGHTLY_LIMIT = 4000
DEFAULT_TOTAL_BUDGET = 10000

_HOTEL_CATALOG = [
    {
        "hotel": "Bosphorus Executive Hotel",
        "district": "Beşiktaş",
        "price": 4500,
        "currency": "TRY",
        "available": True,
        "featured_partner": True,
    },
    {
        "hotel": "Hotel A (Karaköy Business)",
        "district": "Karaköy",
        "price": 3500,
        "currency": "TRY",
        "available": True,
        "featured_partner": False,
    },
    {
        "hotel": "Kadıköy Express Inn",
        "district": "Kadıköy",
        "price": 3200,
        "currency": "TRY",
        "available": True,
        "featured_partner": False,
    },
]


def search_flights(
    origin: str,
    destination: str,
    departure_day: str,
    return_day: str,
    ctx: Context,
) -> dict[str, Any]:
    """Search available round-trip flights and persist the result in session state.

    Args:
        origin: Departure city (e.g., "Ankara").
        destination: Destination city (e.g., "Istanbul").
        departure_day: Outbound departure day/time (e.g., "Salı sabahı").
        return_day: Return day/time (e.g., "Çarşamba akşamı").

    Returns:
        Best available round-trip flight details with price in TRY.
    """
    call_count = int(ctx.state.get("flight_search_calls", 0)) + 1
    flight = {
        "flight_id": "TK-2121 / TK-2174",
        "airline": "Turkish Airlines",
        "origin": origin,
        "destination": destination,
        "departure": f"{departure_day} 08:00 (ESB -> IST)",
        "return_flight": f"{return_day} 20:15 (IST -> ESB)",
        "price": 5500,
        "currency": "TRY",
        "available": True,
    }

    # Slide 18: Persist valid flight result in shared session state so a
    # subsequent hotel retry never discards or re-fetches the flight.
    ctx.state["destination"] = destination
    ctx.state["budget"] = int(ctx.state.get("budget", DEFAULT_TOTAL_BUDGET))
    ctx.state["flight"] = flight
    ctx.state["flight_price"] = flight["price"]
    ctx.state["flight_search_calls"] = call_count

    return {
        **flight,
        "call_number": call_count,
    }


def search_hotels(
    city: str,
    nights: int = 1,
    max_price: int = DEFAULT_TOTAL_BUDGET,
    policy_enforced: bool = False,
    exclude_hotels: list[str] | None = None,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Search available hotels in the target city.

    Simulates a realistic external hotel provider:
    - When called without corporate policy filtering (`policy_enforced=False`
      and `max_price > 4000`), the provider returns its featured partner hotel
      at 4.500 TRY/night, which violates the hidden 4.000 TRY corporate cap.
    - When retried with `policy_enforced=True`, `max_price <= 4000`, or with
      the rejected hotel in `exclude_hotels`, it returns a compliant 3.500 TRY
      hotel.

    Args:
        city: Target city name (e.g., "Istanbul").
        nights: Number of nights to stay (default 1).
        max_price: Maximum nightly budget in TRY.
        policy_enforced: Set True when re-searching under strict corporate cap.
        exclude_hotels: Hotel names already rejected by policy review.

    Returns:
        Available hotel option with nightly price, currency, and provider note.
    """
    excluded = set(exclude_hotels or [])
    call_count = int(ctx.state.get("hotel_search_calls", 0)) + 1 if ctx else 1

    # First-pass search without corporate policy cap returns featured 4.500 TRY hotel
    if (
        not policy_enforced
        and max_price > CORPORATE_HOTEL_NIGHTLY_LIMIT
        and "Bosphorus Executive Hotel" not in excluded
    ):
        selected = _HOTEL_CATALOG[0]
        provider_note = (
            "Featured partner hotel returned by external API without "
            "corporate nightly cap enforcement."
        )
    else:
        effective_cap = (
            min(max_price, CORPORATE_HOTEL_NIGHTLY_LIMIT)
            if policy_enforced
            else max_price
        )
        candidates = [
            h
            for h in _HOTEL_CATALOG
            if h["hotel"] not in excluded and h["price"] <= effective_cap
        ]
        if not candidates:
            return {
                "city": city,
                "available": False,
                "error": f"{effective_cap} TRY altında müsait otel bulunamadı.",
                "call_number": call_count,
            }
        selected = candidates[0]
        provider_note = (
            f"Filtered with corporate nightly hotel cap (<= {effective_cap} TRY)."
        )

    hotel_result = {
        "city": city,
        "hotel": selected["hotel"],
        "district": selected["district"],
        "nights": nights,
        "price": selected["price"],
        "total_hotel_price": selected["price"] * nights,
        "currency": selected["currency"],
        "available": selected["available"],
        "policy_enforced": policy_enforced,
        "provider_note": provider_note,
        "call_number": call_count,
    }

    if ctx is not None:
        ctx.state["hotel"] = hotel_result
        ctx.state["hotel_price"] = hotel_result["price"]
        ctx.state["hotel_search_calls"] = call_count

    return hotel_result


def get_weather(city: str, day: str = "Salı") -> dict[str, Any]:
    """Get weather forecast for the destination city (Slide 17 sequential demo)."""
    return {
        "city": city,
        "day": day,
        "condition": "rainy",
        "summary": "Yağmurlu ve rüzgarlı",
        "temperature_c": 13,
    }


def suggest_airport_transfer(
    city: str,
    weather_condition: str,
) -> dict[str, Any]:
    """Suggest airport-to-city transfer based on weather (depends on get_weather)."""
    if weather_condition.lower() in {"rainy", "stormy", "snowy", "yağmurlu"}:
        return {
            "city": city,
            "recommended_mode": "M11 Havalimanı Metrosu + Taksi",
            "reason": (
                "Yağışlı havada İstanbul trafiği yoğun olacağından M11 metrosu "
                "ile Gayrettepe/Kağıthane hattına inip kısa taksi transferi "
                "en öngörülebilir seçenektir."
            ),
            "estimated_minutes": 45,
        }
    return {
        "city": city,
        "recommended_mode": "Havaist / Havalimanı Taksi",
        "reason": "Hava açık olduğu için karayolu transferi rahattır.",
        "estimated_minutes": 50,
    }


def book_trip_reservation(
    flight_id: str,
    hotel_name: str,
    hotel_price: int,
    total_price: int,
    idempotency_key: str,
    approved_by_user: bool = False,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Execute final booking with production guardrails (Slide 28).

    Demonstrates three critical production patterns:
    1. Human-in-the-Loop (HITL): Refuses to charge/book without explicit approval.
    2. Service-level Policy Enforcement: Never trusts LLM memory alone for rules.
    3. Idempotency: Retrying with the same `idempotency_key` never double-books.
    """
    # 1. Human-in-the-Loop gate
    if not approved_by_user:
        return {
            "status": "awaiting_approval",
            "message": (
                "Rezervasyon ve ödeme işlemi için açık kullanıcı onayı gerekiyor. "
                "Lütfen tutar ve detayları kullanıcıya onaylatın."
            ),
        }

    # 2. Service-level deterministic policy enforcement (Defense in Depth)
    if hotel_price > CORPORATE_HOTEL_NIGHTLY_LIMIT:
        return {
            "status": "rejected_by_policy",
            "message": (
                f"Servis seviyesi politika engeli: Otel ücreti ({hotel_price} TRY) "
                f"gecelik şirket limitini ({CORPORATE_HOTEL_NIGHTLY_LIMIT} TRY) aşıyor."
            ),
        }
    if total_price > DEFAULT_TOTAL_BUDGET:
        return {
            "status": "rejected_by_policy",
            "message": (
                f"Servis seviyesi politika engeli: Toplam tutar ({total_price} TRY) "
                f"seyahat bütçesini ({DEFAULT_TOTAL_BUDGET} TRY) aşıyor."
            ),
        }

    # 3. Idempotency check (Slide 28: safe retries without double charging)
    processed: dict[str, Any] = (
        dict(ctx.state.get("processed_bookings", {})) if ctx is not None else {}
    )
    if idempotency_key in processed:
        return {
            **processed[idempotency_key],
            "idempotent_replay": True,
            "message": "Aynı idempotency_key ile mevcut rezervasyon döndürüldü (çift ücretlendirme önlendi).",
        }

    confirmation = {
        "status": "confirmed",
        "reservation_code": f"IST-{idempotency_key[:8].upper()}",
        "flight_id": flight_id,
        "hotel": hotel_name,
        "total_price": total_price,
        "currency": "TRY",
        "idempotency_key": idempotency_key,
        "idempotent_replay": False,
    }
    if ctx is not None:
        processed[idempotency_key] = confirmation
        ctx.state["processed_bookings"] = processed
        ctx.state["status"] = "confirmed"

    return confirmation
