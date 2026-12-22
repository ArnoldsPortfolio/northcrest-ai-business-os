"""Receptionist tool ports. Fakes stand in until calendar and transfer adapters land."""

from typing import Protocol


class AvailabilityPort(Protocol):
    def get_availability(self, job_type: str, address: str, earliest_date: str) -> dict: ...


class BookingPort(Protocol):
    def book_appointment(self, slot_id: str, details: dict, problem: str) -> dict: ...


class TransferPort(Protocol):
    def transfer_to_human(self, reason: str, summary: str) -> dict: ...

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict: ...
