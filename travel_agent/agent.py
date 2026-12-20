"""Slide 17 & Slide 27 Demo — ADK 2.0 Multi-Agent Hybrid Workflow.

Showcases all three orchestration patterns from the DevFest Bursa talk in one
deterministic, observable ADK 2.0 graph workflow:

1. PARALLEL EXECUTION (Fan-Out / JoinNode):
   `flight_agent` and `hotel_agent` run concurrently from `START`.
2. DETERMINISTIC POLICY CHECK (Hybrid Architecture — Zero LLM tokens):
   `review_travel_policy` checks `hotel_price <= 4.000 TRY` and
   `total_price <= 10.000 TRY` in pure Python.
3. CONDITIONAL SELECTIVE RETRY LOOP:
   When the first hotel comes back at 4.500 TRY, `review_travel_policy` emits
   `ctx.route = "retry_hotel"`, re-running ONLY `hotel_agent`.
   `flight_agent` is NOT called again — ADK's `JoinNode` preserves the prior
   flight result and waits only for the new `hotel_agent` output!
4. SEQUENTIAL DEPENDENCY + HUMAN-IN-THE-LOOP SUMMARY:
   Once approved (5.500 + 3.500 = 9.000 TRY), `fetch_weather_step` feeds into
   `suggest_transfer_step`, and `itinerary_presenter_agent` presents the final
   plan with `status = "awaiting_approval"` for explicit user sign-off.
"""

from __future__ import annotations

import os

from google.adk import Agent, Workflow
from google.adk.workflow import JoinNode, START

from .policy import (
    fetch_weather_step,
    review_travel_policy,
    suggest_transfer_step,
)
from .tools import search_flights, search_hotels

MODEL = os.getenv("ADK_MODEL", "gemini-3.5-flash")

# ---------------------------------------------------------------------------
# 1. Specialist Agents (Slide 6, 21, 24)
# ---------------------------------------------------------------------------

flight_agent = Agent(
    name="flight_agent",
    model=MODEL,
    description="Ankara-İstanbul gidiş-dönüş uçuşlarını araştıran uzman agent.",
    instruction=(
        "Sen yalnızca uçuş araştırmasından sorumlu uzman bir agent'sın.\n"
        "Kullanıcının seyahat talebine göre `search_flights` aracını tam olarak "
        "bir kez çağır (origin, destination, departure_day, return_day).\n"
        "Araçtan dönen uçuş bilgisini ve fiyatını kısa ve net bir şekilde özetle."
    ),
    tools=[search_flights],
)

hotel_agent = Agent(
    name="hotel_agent",
    model=MODEL,
    description="İstanbul otel araması ve şirket politikasına göre yeniden arama yapan uzman agent.",
    instruction=(
        "Sen yalnızca otel araştırmasından sorumlu uzman bir agent'sın.\n"
        "- Eğer gelen girdi bir kullanıcının ilk seyahat talebiyse, kullanıcının "
        "verdiği genel bütçeyle `search_hotels(city='Istanbul', nights=1, max_price=10000)` "
        "çağrısını yap (`policy_enforced` parametresini False bırak).\n"
        "- Eğer gelen girdi bir şirket politikası ihlali / retry talimatı içeriyorsa "
        "(`decision: retry_hotel`), talimattaki `max_allowed_hotel_price`, "
        "`policy_enforced=True` ve `exclude_hotels` değerlerini kullanarak "
        "`search_hotels` aracını tekrar çağır.\n"
        "Araçtan dönen otel adını, fiyatını ve müsaitlik durumunu kısaca raporla."
    ),
    tools=[search_hotels],
)

itinerary_presenter_agent = Agent(
    name="itinerary_presenter_agent",
    model=MODEL,
    description="Onaylanan seyahat planını ve havalimanı transfer önerisini kullanıcıya sunan agent.",
    instruction=(
        "Sen kurumsal seyahat asistanının son sunum katmanısın.\n"
        "Sana verilen onaylanmış seyahat planı, hava durumu ve transfer bilgisini "
        "kullanarak kullanıcıya temiz, maddeli ve Türkçe bir özet sun:\n"
        "1. Uçuş detayları ve ücreti (TRY)\n"
        "2. Otel detayları ve ücreti (TRY)\n"
        "3. Toplam maliyet ve bütçe uyumu\n"
        "4. Eğer `retry_count > 0` ise: İlk otelin gecelik 4.000 TL şirket "
        "politikasını aştığı için reddedildiğini, uçuş sonucunun korunarak "
        "yalnızca otel aramasının tekrarlandığını kısaca belirt.\n"
        "5. Hava durumuna göre önerilen havalimanı ulaşımını ekle.\n"
        "6. Son olarak bunun henüz kesin rezervasyon olmadığını (durum: "
        "`awaiting_approval`) belirt ve rezervasyon/ödeme işlemi için "
        "kullanıcıdan açık onay iste."
    ),
)

fallback_agent = Agent(
    name="fallback_agent",
    model=MODEL,
    description="Maksimum deneme aşıldığında kullanıcıya alternatif sunan agent.",
    instruction=(
        "Belirlenen şirket politikası ve bütçe sınırları içinde uygun otel "
        "bulunamadı. Kullanıcıya durumu nazikçe açıkla ve alternatif tarih, "
        "farklı ilçe/lokasyon veya bütçe güncellemesi öner."
    ),
)

# ---------------------------------------------------------------------------
# 2. ADK 2.0 Graph-Based Workflow (Slide 14, 17, 22, 27)
# ---------------------------------------------------------------------------

join_initial_search = JoinNode(name="join_initial_search")

root_agent = Workflow(
    name="travel_planner_workflow",
    description=(
        "İstanbul İş Seyahati Planlayıcısı: Paralel uçuş+otel araması, "
        "deterministik Python politika kontrolü, yalnızca otel için koşullu "
        "tekrar döngüsü ve sıralı hava durumu -> ulaşım önerisi."
    ),
    edges=[
        # Parallel Fan-Out & Fan-In (Slide 17)
        (START, (flight_agent, hotel_agent), join_initial_search),
        # Deterministic Policy Review — Zero LLM tokens (Slide 13 & 17)
        (join_initial_search, review_travel_policy),
        # Conditional Routing: retry ONLY hotel_agent, or proceed sequentially
        (
            review_travel_policy,
            {
                "retry_hotel": hotel_agent,
                "approved": fetch_weather_step,
                "max_retries_exceeded": fallback_agent,
            },
        ),
        # Sequential Dependency: Weather -> Transfer -> Final Presentation (Slide 17)
        (fetch_weather_step, suggest_transfer_step, itinerary_presenter_agent),
    ],
)
