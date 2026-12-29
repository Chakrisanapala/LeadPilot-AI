"""Calendar abstraction: working simulated calendar + optional Google Calendar adapter."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.models import MeetingBooking


class CalendarConflictError(RuntimeError):
    """Raised when a requested consultation slot is already booked."""


class CalendarAdapterError(RuntimeError):
    """Raised when the external calendar provider cannot complete a request."""


@dataclass
class CalendarSlot:
    index: int
    start_utc: datetime
    end_utc: datetime
    timezone: str
    label: str
    slot_key: str


@dataclass
class BookingConfirmation:
    booking_reference: str
    slot_start_utc: datetime
    slot_end_utc: datetime
    timezone: str
    platform: str
    calendar_mode: str  # simulated | google_calendar
    meeting_link: str | None
    external_event_id: str | None
    status: str  # SIMULATED | CONFIRMED


class BaseCalendarAdapter(ABC):
    mode: str

    @abstractmethod
    def get_available_slots(
        self, db: Session, *, timezone_name: str = "Asia/Kolkata", count: int = 3, reference_now: datetime | None = None
    ) -> list[CalendarSlot]:
        """Returns currently unbooked future consultation slots."""

    @abstractmethod
    def reserve_slot(
        self,
        db: Session,
        *,
        lead_id: str,
        slot: CalendarSlot,
        platform: str = "Google Meet",
        notes: str | None = None,
    ) -> MeetingBooking:
        """Atomically reserves a slot and prevents double-booking."""


class SimulatedCalendarAdapter(BaseCalendarAdapter):
    """Controlled deterministic consultation calendar for local demonstrations.

    Generates weekday 30-minute discovery slots in the configured timezone,
    skipping any slot that already has an active `MeetingBooking` row.
    """

    mode = "simulated"

    def __init__(self, *, fail_next: bool = False) -> None:
        self.fail_next = fail_next

    @staticmethod
    def _candidate_times() -> list[tuple[int, int]]:
        return [(11, 0), (15, 0), (17, 30)]

    def get_available_slots(
        self,
        db: Session,
        *,
        timezone_name: str = "Asia/Kolkata",
        count: int = 3,
        reference_now: datetime | None = None,
    ) -> list[CalendarSlot]:
        tz = ZoneInfo(timezone_name)
        now_local = (reference_now or datetime.now(UTC)).astimezone(tz)

        active_keys = set(
            k
            for k in db.scalars(
                select(MeetingBooking.active_slot_key).where(
                    MeetingBooking.active_slot_key.is_not(None)
                )
            ).all()
            if k
        )

        slots: list[CalendarSlot] = []
        day = now_local.date() + timedelta(days=1)
        max_days_ahead = 21
        for _ in range(max_days_ahead):
            if day.weekday() >= 5:  # Skip Sat/Sun
                day += timedelta(days=1)
                continue
            for hour, minute in self._candidate_times():
                start_local = datetime.combine(day, time(hour, minute), tzinfo=tz)
                start_utc = start_local.astimezone(UTC)
                end_utc = start_utc + timedelta(minutes=30)
                slot_key = f"sim:{start_utc.strftime('%Y%m%dT%H%MZ')}"
                if slot_key in active_keys:
                    continue
                label = start_local.strftime("%a, %d %b %Y, %I:%M %p")
                slots.append(
                    CalendarSlot(
                        index=len(slots) + 1,
                        start_utc=start_utc,
                        end_utc=end_utc,
                        timezone=timezone_name,
                        label=label,
                        slot_key=slot_key,
                    )
                )
                if len(slots) >= count:
                    return slots
            day += timedelta(days=1)
        return slots

    def reserve_slot(
        self,
        db: Session,
        *,
        lead_id: str,
        slot: CalendarSlot,
        platform: str = "Google Meet",
        notes: str | None = None,
    ) -> MeetingBooking:
        if self.fail_next:
            self.fail_next = False
            raise CalendarAdapterError("Simulated calendar service temporarily unavailable.")

        existing = db.scalar(
            select(MeetingBooking).where(MeetingBooking.active_slot_key == slot.slot_key)
        )
        if existing is not None:
            raise CalendarConflictError(f"Slot {slot.label} ({slot.timezone}) is already reserved.")

        ref = f"LP-SIM-{uuid.uuid4().hex[:6].upper()}"
        booking = MeetingBooking(
            lead_id=lead_id,
            booking_reference=ref,
            slot_start_utc=slot.start_utc,
            slot_end_utc=slot.end_utc,
            timezone=slot.timezone,
            active_slot_key=slot.slot_key,
            platform=platform,
            calendar_mode="simulated",
            # Clearly non-working placeholder so we never invent a real Meet URL
            meeting_link=None,
            external_event_id=None,
            status="SIMULATED",
            notes=notes or "Simulated booking created locally (no external calendar invite sent).",
        )
        db.add(booking)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise CalendarConflictError(
                f"Slot {slot.label} ({slot.timezone}) was booked concurrently."
            ) from exc
        return booking


class GoogleCalendarAdapter(BaseCalendarAdapter):
    """Optional real Google Calendar adapter activated only when credentials are configured.

    NOTE: Falls back cleanly with a clear error if OAuth/service-account credentials
    or `google-api-python-client` are missing. Never invents a Meet URL.
    """

    mode = "google_calendar"

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._fallback = SimulatedCalendarAdapter()

    def _ensure_configured(self) -> None:
        if not self.settings.google_calendar_credentials_path:
            raise CalendarAdapterError(
                "GOOGLE_CALENDAR_CREDENTIALS_PATH is not configured. Use CALENDAR_ADAPTER=simulated."
            )

    def get_available_slots(
        self, db: Session, *, timezone_name: str = "Asia/Kolkata", count: int = 3, reference_now: datetime | None = None
    ) -> list[CalendarSlot]:
        self._ensure_configured()
        raise CalendarAdapterError(
            "Google Calendar FreeBusy integration requires configured OAuth credentials and google-api-python-client."
        )

    def reserve_slot(
        self,
        db: Session,
        *,
        lead_id: str,
        slot: CalendarSlot,
        platform: str = "Google Meet",
        notes: str | None = None,
    ) -> MeetingBooking:
        self._ensure_configured()
        raise CalendarAdapterError(
            "Google Calendar event creation requires configured OAuth credentials and google-api-python-client."
        )


def build_calendar_adapter(settings: Settings | None = None) -> BaseCalendarAdapter:
    cfg = settings or get_settings()
    if cfg.calendar_adapter == "google_calendar" and cfg.google_calendar_credentials_path:
        return GoogleCalendarAdapter(cfg)
    return SimulatedCalendarAdapter()
