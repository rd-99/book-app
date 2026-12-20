"""A push sender that reaches no phone: it logs each push and keeps the latest ones."""

import json
import logging
from collections import deque

from adapters.push.protocol import Push

logger = logging.getLogger(__name__)

_KEPT = 100


class FakePushSender:
    def __init__(self) -> None:
        self.sent: deque[Push] = deque(maxlen=_KEPT)

    async def send(self, push: Push) -> None:
        self.sent.append(push)
        logger.info("Fake push (%s): %s", push.type, json.dumps(push.payload, ensure_ascii=False))
