"""End-to-end deterministic verification of the DevFest Bursa ADK 2.0 demo.

Runs the real ADK 2.0 `Workflow` through ADK's `Runner` and
`InMemorySessionService` with a lightweight mock `BaseLlm` (no network or
API key required). Verifies:
1. Parallel execution of `flight_agent` and `hotel_agent` -> `JoinNode`.
2. First hotel call returns 4.500 TRY -> deterministic `review_travel_policy`
   routes ONLY to `hotel_agent` (`retry_hotel`).
3. `flight_agent` is NOT called a second time (`flight_search_calls == 1`).
4. Second hotel call returns 3.500 TRY -> approved (total 9.000 TRY <= 10.000 TRY).
5. Session state matches Slide 18 (`status == 'awaiting_approval'`, `retry_count == 1`).
6. Sequential dependency `fetch_weather_step` -> `suggest_transfer_step` runs
   before `itinerary_presenter_agent`.
7. Production guardrails in `book_trip_reservation` (HITL, policy, idempotency).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
import unittest

from google.adk import Agent, Runner, Workflow
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.sessions import InMemorySessionService
from google.adk.workflow import JoinNode, START
from google.genai import types

from travel_agent.policy import (
    fetch_weather_step,
    review_travel_policy,
    suggest_transfer_step,
)
from travel_agent.tools import (
    book_trip_reservation,
    search_flights,
    search_hotels,
)


class _ScriptedDemoLlm(BaseLlm):
    """Deterministic mock LLM that plays the exact DevFest Bursa tool-call script."""

    model: str = "scripted-demo-llm"
    role_name: str = "generic"

    async def generate_content_async(
        self,
        llm_request: LlmRequest,
        stream: bool = False,
    ) -> AsyncGenerator[LlmResponse, None]:
        # Check if the latest content already contains a function response
        last_parts = (
            llm_request.contents[-1].parts if llm_request.contents else []
        ) or []
        func_responses = [p.function_response for p in last_parts if p.function_response]

        if func_responses:
            fr = func_responses[0]
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[types.Part(text=f"{self.role_name} completed: {fr.response}")],
                )
            )
            return

        # Extract text from the latest prompt/input to distinguish retry vs initial
        last_text = " ".join(p.text for p in last_parts if p.text)

        if self.role_name == "flight_agent":
            yield LlmResponse(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                id="fc_flight_1",
                                name="search_flights",
                                args={
                                    "origin": "Ankara",
                                    "destination": "Istanbul",
                                    "departure_day": "Salı sabahı",
                                    "return_day": "Çarşamba akşamı",
                                },
                            )
                        )
                    ],
                )
            )
            return

        if self.role_name == "hotel_agent":
            if "retry_hotel" in last_text or "policy_enforced=True" in last_text:
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part(
                                function_call=types.FunctionCall(
                                    id="fc_hotel_2",
                                    name="search_hotels",
                                    args={
                                        "city": "Istanbul",
                                        "nights": 1,
                                        "max_price": 4000,
                                        "policy_enforced": True,
                                        "exclude_hotels": [
                                            "Bosphorus Executive Hotel"
                                        ],
                                    },
                                )
                            )
                        ],
                    )
                )
            else:
                yield LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part(
                                function_call=types.FunctionCall(
                                    id="fc_hotel_1",
                                    name="search_hotels",
                                    args={
                                        "city": "Istanbul",
                                        "nights": 1,
                                        "max_price": 10000,
                                        "policy_enforced": False,
                                    },
                                )
                            )
                        ],
                    )
                )
            return

        # Presenter / Fallback text response
        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[
                    types.Part(
                        text=(
                            "Seyahat planınız hazır: Uçuş 5.500 TL + Hotel A 3.500 TL = "
                            "Toplam 9.000 TL. Rezervasyon için onayınızı bekliyorum "
                            "(status: awaiting_approval)."
                        )
                    )
                ],
            )
        )


def _build_test_workflow() -> Workflow:
    """Build the same graph topology as travel_agent.agent with scripted mock LLMs."""
    flight_agent = Agent(
        name="flight_agent",
        model=_ScriptedDemoLlm(role_name="flight_agent"),
        tools=[search_flights],
    )
    hotel_agent = Agent(
        name="hotel_agent",
        model=_ScriptedDemoLlm(role_name="hotel_agent"),
        tools=[search_hotels],
    )
    presenter_agent = Agent(
        name="itinerary_presenter_agent",
        model=_ScriptedDemoLlm(role_name="presenter"),
    )
    fallback_agent = Agent(
        name="fallback_agent",
        model=_ScriptedDemoLlm(role_name="fallback"),
    )
    join_node = JoinNode(name="join_initial_search")

    return Workflow(
        name="travel_planner_workflow_test",
        edges=[
            (START, (flight_agent, hotel_agent), join_node),
            (join_node, review_travel_policy),
            (
                review_travel_policy,
                {
                    "retry_hotel": hotel_agent,
                    "approved": fetch_weather_step,
                    "max_retries_exceeded": fallback_agent,
                },
            ),
            (fetch_weather_step, suggest_transfer_step, presenter_agent),
        ],
    )


class TravelWorkflowDemoTest(unittest.TestCase):
    def test_selective_hotel_retry_preserves_flight_and_state(self) -> None:
        async def _run() -> tuple[dict, list[str]]:
            session_service = InMemorySessionService()
            workflow = _build_test_workflow()
            runner = Runner(
                app_name="devfest_bursa_test",
                node=workflow,
                session_service=session_service,
                auto_create_session=True,
            )

            user_msg = types.Content(
                role="user",
                parts=[
                    types.Part(
                        text=(
                            "Salı sabahı Ankara'dan İstanbul'a gitmek ve çarşamba "
                            "akşamı dönmek istiyorum. Bir gecelik otel bul. "
                            "Toplam bütçem 10.000 TL."
                        )
                    )
                ],
            )

            tool_calls_log: list[str] = []
            async for event in runner.run_async(
                user_id="speaker",
                session_id="slide27_demo",
                new_message=user_msg,
            ):
                for fc in event.get_function_calls():
                    tool_calls_log.append(f"{fc.name}({fc.args})")

            session = await session_service.get_session(
                app_name="devfest_bursa_test",
                user_id="speaker",
                session_id="slide27_demo",
            )
            assert session is not None
            return dict(session.state), tool_calls_log

        state, tool_calls = asyncio.run(_run())

        # Verify Slide 27 core promise: flight called ONCE, hotel called TWICE
        self.assertEqual(state["flight_search_calls"], 1)
        self.assertEqual(state["hotel_search_calls"], 2)
        self.assertEqual(
            sum(1 for c in tool_calls if c.startswith("search_flights")), 1
        )
        self.assertEqual(
            sum(1 for c in tool_calls if c.startswith("search_hotels")), 2
        )

        # Verify Slide 18 state snapshot
        self.assertEqual(state["destination"], "Istanbul")
        self.assertEqual(state["budget"], 10000)
        self.assertEqual(state["flight_price"], 5500)
        self.assertEqual(state["hotel_price"], 3500)
        self.assertEqual(state["total_price"], 9000)
        self.assertEqual(state["retry_count"], 1)
        self.assertEqual(state["status"], "awaiting_approval")
        self.assertEqual(state["rejected_hotels"], ["Bosphorus Executive Hotel"])

        # Verify Slide 17 sequential weather -> airport transfer dependency
        self.assertEqual(state["weather"]["condition"], "rainy")
        self.assertIn("M11", state["airport_transfer"]["recommended_mode"])

    def test_production_booking_guardrails(self) -> None:
        # 1. HITL: must reject without user approval
        res_no_approval = book_trip_reservation(
            flight_id="TK-2121 / TK-2174",
            hotel_name="Hotel A (Karaköy Business)",
            hotel_price=3500,
            total_price=9000,
            idempotency_key="trip-ist-2026-001",
            approved_by_user=False,
        )
        self.assertEqual(res_no_approval["status"], "awaiting_approval")

        # 2. Service-level policy check: rejects > 4000 TRY hotel even if approved
        res_policy_fail = book_trip_reservation(
            flight_id="TK-2121 / TK-2174",
            hotel_name="Bosphorus Executive Hotel",
            hotel_price=4500,
            total_price=10000,
            idempotency_key="trip-ist-2026-002",
            approved_by_user=True,
        )
        self.assertEqual(res_policy_fail["status"], "rejected_by_policy")

        # 3. Idempotency: calling twice with same key does not double-book
        class _FakeCtx:
            def __init__(self) -> None:
                self.state: dict = {}

        ctx = _FakeCtx()
        first = book_trip_reservation(
            flight_id="TK-2121 / TK-2174",
            hotel_name="Hotel A (Karaköy Business)",
            hotel_price=3500,
            total_price=9000,
            idempotency_key="trip-ist-2026-003",
            approved_by_user=True,
            ctx=ctx,  # type: ignore[arg-type]
        )
        second = book_trip_reservation(
            flight_id="TK-2121 / TK-2174",
            hotel_name="Hotel A (Karaköy Business)",
            hotel_price=3500,
            total_price=9000,
            idempotency_key="trip-ist-2026-003",
            approved_by_user=True,
            ctx=ctx,  # type: ignore[arg-type]
        )
        self.assertEqual(first["status"], "confirmed")
        self.assertFalse(first["idempotent_replay"])
        self.assertEqual(second["reservation_code"], first["reservation_code"])
        self.assertTrue(second["idempotent_replay"])


if __name__ == "__main__":
    unittest.main()
