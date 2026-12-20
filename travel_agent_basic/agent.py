"""Slide 26 Demo — Setup & Your First Tool-Using Agent.

Minimal, single-agent ADK 2.0 starter designed to demonstrate:
1. Defining Python functions with type hints & docstrings (auto tool schema).
2. Attaching tools to an `Agent` with clear `description` and `instruction`.
3. Inspecting function call & function response events in `adk web`.
"""

import os
from google.adk import Agent

MODEL = os.getenv("ADK_MODEL", "gemini-3.5-flash")


def search_flights(
    origin: str,
    destination: str,
    departure_day: str,
    return_day: str,
) -> dict:
    """Search available round-trip flights between two cities.

    Args:
        origin: Departure city (e.g., "Ankara").
        destination: Arrival city (e.g., "Istanbul").
        departure_day: Outbound travel day/time (e.g., "Salı sabahı").
        return_day: Return travel day/time (e.g., "Çarşamba akşamı").

    Returns:
        A dictionary containing the best available round-trip flight option.
    """
    return {
        "status": "available",
        "flight_id": "TK-2121 / TK-2174",
        "airline": "Turkish Airlines",
        "origin": origin,
        "destination": destination,
        "departure": f"{departure_day} 08:00 (ESB -> IST)",
        "return_flight": f"{return_day} 20:15 (IST -> ESB)",
        "price": 5500,
        "currency": "TRY",
    }


def search_hotels(
    city: str,
    max_price: int = 4000,
    nights: int = 1,
) -> dict:
    """Search available hotels in the given city within the specified budget.

    Args:
        city: City name where the hotel is needed (e.g., "Istanbul").
        max_price: Maximum nightly hotel price in TRY.
        nights: Number of nights to stay.

    Returns:
        A dictionary with hotel name, nightly price, currency, and availability.
    """
    if max_price >= 4500:
        return {
            "city": city,
            "hotel": "Bosphorus Executive Hotel",
            "nights": nights,
            "price": 4500,
            "currency": "TRY",
            "available": True,
        }

    return {
        "city": city,
        "hotel": "Hotel A (Karaköy Business)",
        "nights": nights,
        "price": 3500,
        "currency": "TRY",
        "available": True,
    }


root_agent = Agent(
    name="travel_agent_basic",
    model=MODEL,
    description="Ankara-İstanbul iş seyahati için uçuş ve otel arayan temel agent.",
    instruction=(
        "Sen yardımcı bir kurumsal seyahat asistanısın. "
        "Kullanıcı iş seyahati planlamak istediğinde:\n"
        "1. `search_flights` aracı ile gidiş-dönüş uçuşlarını ara.\n"
        "2. `search_hotels` aracı ile konaklama seçeneklerini ara "
        "(şirket otel limiti gecelik 4.000 TL'dir).\n"
        "3. Toplam maliyeti hesapla ve kullanıcıya net, Türkçe bir özet sun.\n"
        "Gerçek veriler yerine asla fiyat uydurma; sadece araçlardan dönen "
        "sonuçları kullan."
    ),
    tools=[search_flights, search_hotels],
)
