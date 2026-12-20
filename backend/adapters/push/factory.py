"""Builds the push sender from settings."""

from adapters.push.fake import FakePushSender
from adapters.push.protocol import PushSender
from app.settings import PushSenderKind, Settings


def build_push_sender(settings: Settings) -> PushSender:
    match settings.push_sender:
        case PushSenderKind.FAKE:
            return FakePushSender()
