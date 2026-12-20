"""The push interface. A push is already in APNs' own terms, so a sender only delivers it."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol


class PushType(StrEnum):
    """APNs' ``apns-push-type``."""

    ALERT = "alert"
    LIVE_ACTIVITY = "liveactivity"


@dataclass(frozen=True, slots=True)
class Push:
    type: PushType
    token: str = field(repr=False)  # whoever has it can be told apart, so it stays out of logs
    payload: Mapping[str, Any]  # the JSON body, exactly as the phone gets it
    # ``apns-collapse-id``: a notification replaces the one with the same ID on the phone.
    collapse_id: str | None = None


class PushError(Exception):
    """The push wasn't delivered."""


class PushTokenGoneError(PushError):
    """The token will never work again (the app was deleted, or iOS replaced it): forget it."""


class PushSender(Protocol):
    async def send(self, push: Push) -> None:
        """Deliver one push. Raises ``PushTokenGoneError`` or ``PushError``."""
        ...
