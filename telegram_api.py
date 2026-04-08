"""
telegram_api.py — Thin async wrapper around Telegram Bot API
Uses httpx. No heavy SDK dependency.
"""

import time
import httpx
from typing import Optional


class TelegramAPI:
    BASE = "https://api.telegram.org/bot{token}/{method}"

    def __init__(self, token: str):
        self.token = token

    def _url(self, method: str) -> str:
        return self.BASE.format(token=self.token, method=method)

    async def _post(self, method: str, **kwargs) -> dict:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(self._url(method), json=kwargs)
            r.raise_for_status()
            data = r.json()
            if not data.get("ok"):
                raise RuntimeError(f"Telegram API error [{method}]: {data}")
            return data.get("result", {})

    async def send_message(self, chat_id: int | str, text: str,
                           parse_mode: str = "Markdown") -> dict:
        return await self._post(
            "sendMessage",
            chat_id=chat_id,
            text=text,
            parse_mode=parse_mode,
        )

    async def create_invite_link(self, chat_id: int, name: str,
                                  member_limit: int = 1,
                                  expire_date: Optional[int] = None) -> Optional[str]:
        """Create a one-time invite link. Returns the invite URL string."""
        payload = {
            "chat_id": chat_id,
            "name": name,
            "member_limit": member_limit,
            "creates_join_request": False,
        }
        if expire_date:
            payload["expire_date"] = expire_date
        else:
            # Default: 7 days from now
            payload["expire_date"] = int(time.time()) + 86400 * 7

        try:
            result = await self._post("createChatInviteLink", **payload)
            return result.get("invite_link")
        except Exception as e:
            print(f"[TG] create_invite_link failed: {e}")
            return None

    async def kick_member(self, chat_id: int, user_id: int) -> bool:
        """Ban (kick) a member from the group, then immediately unban so they
        could rejoin in the future if they pay."""
        try:
            await self._post("banChatMember", chat_id=chat_id, user_id=user_id)
            # Immediately unban so they can rejoin after paying
            await self._post("unbanChatMember", chat_id=chat_id, user_id=user_id,
                             only_if_banned=True)
            return True
        except Exception as e:
            print(f"[TG] kick_member failed for {user_id}: {e}")
            return False

    async def get_chat_members_count(self, chat_id: int) -> int:
        result = await self._post("getChatMemberCount", chat_id=chat_id)
        return result if isinstance(result, int) else 0

    async def set_webhook(self, url: str, secret_token: str = "") -> bool:
        payload: dict = {"url": url, "allowed_updates": ["message", "chat_member"]}
        if secret_token:
            payload["secret_token"] = secret_token
        result = await self._post("setWebhook", **payload)
        print(f"[TG] Webhook set: {result}")
        return True

    async def delete_webhook(self) -> bool:
        await self._post("deleteWebhook")
        return True

    async def get_me(self) -> dict:
        return await self._post("getMe")
