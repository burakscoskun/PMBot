from __future__ import annotations

import json
import sys
from urllib.request import Request, urlopen

from src.models.schemas import AlertPayload


class AlertDispatcher:
    def __init__(self, webhook_url: str | None = None) -> None:
        self.webhook_url = webhook_url

    async def aclose(self) -> None:
        return None

    async def dispatch(self, alert: AlertPayload) -> None:
        print(alert.message, file=sys.stdout)
        print(json.dumps(alert.json_payload, indent=2), file=sys.stdout)
        if self.webhook_url:
            request = Request(
                self.webhook_url,
                data=json.dumps(alert.json_payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(request, timeout=10):
                pass
