"""The app stores only the client's hint, never the family code word."""

from typing import Any

from httpx import AsyncClient

from tests.test_mobile_gateway import login
from tests.test_mobile_gateway import mobile_world as mobile_world

PATH = "/mobile/v1/protection/code-word"


async def test_hint_is_saved_read_and_removed(mobile_world: tuple[AsyncClient, Any]) -> None:
    client, _ = mobile_world
    auth = await login(client)
    assert (await client.get(PATH, headers=auth)).json() == {"enabled": False, "hint": None}
    extra = await client.put(PATH, headers=auth, json={"hint": "Дача", "word": "secret"})
    assert extra.status_code == 422  # the word itself is not accepted
    saved = await client.put(PATH, headers=auth, json={"hint": "  Кличка собаки  "})
    assert saved.json() == {"enabled": True, "hint": "Кличка собаки"}
    assert (await client.delete(PATH, headers=auth)).json()["enabled"] is False
    assert (await client.get(PATH)).status_code in (401, 403)
