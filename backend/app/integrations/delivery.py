"""Simulated outbound message delivery adapter with strict pre-dispatch safety checks.

Never reports simulated messages as delivered to real customers.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.guardrails.safety import validate_outbound_message


class DeliveryFailureError(RuntimeError):
    """Raised when a delivery adapter fails to transmit a message."""


@dataclass
class DeliveryResult:
    status: str  # SIMULATED | SENT | FAILED | SUPPRESSED
    adapter: str
    error: str | None = None


class SimulatedDeliveryAdapter:
    """Safe local adapter that validates outbound policy and records delivery as SIMULATED."""

    adapter_name = "simulated"

    def __init__(self, *, fail_next: bool = False) -> None:
        self.fail_next = fail_next

    def send(self, *, body: str, recipient_hint: str, channel: str) -> DeliveryResult:
        ok, violations = validate_outbound_message(body, allow_sim_meet_link=True)
        if not ok:
            return DeliveryResult(
                status="SUPPRESSED",
                adapter=self.adapter_name,
                error=f"Outbound safety guardrail blocked message: {'; '.join(violations)}",
            )
        if self.fail_next:
            self.fail_next = False
            raise DeliveryFailureError("Simulated delivery adapter outage.")
        return DeliveryResult(status="SIMULATED", adapter=self.adapter_name)
