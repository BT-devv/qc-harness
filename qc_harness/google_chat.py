"""Read-only Chat adapter. Credentials remain exclusively managed by gws."""
import json
import os
import re
import subprocess
import time
import random
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional

SPACE = re.compile(r"spaces/[A-Za-z0-9_-]+")
SCOPES = ("https://www.googleapis.com/auth/chat.spaces.readonly",
          "https://www.googleapis.com/auth/chat.messages.readonly")


class ChatError(RuntimeError):
    """Safe category only: never include API payloads, stderr or tokens."""


@dataclass(frozen=True)
class Policy:
    approved_spaces: tuple = ()
    allow_space_inventory: bool = False
    allow_all_spaces: bool = False
    page_size: int = 25
    max_pages: int = 10

    @classmethod
    def from_config(cls, data: dict) -> "Policy":
        """Build from config/chat.json; non-read keys (e.g. notify_spaces) belong to qc_harness.chat_access."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def __post_init__(self):
        if not isinstance(self.approved_spaces, (tuple, list)) or any(
            not isinstance(s, str) or not SPACE.fullmatch(s) for s in self.approved_spaces
        ):
            raise ValueError("Invalid approved_spaces")
        object.__setattr__(self, "approved_spaces", tuple(self.approved_spaces))
        if type(self.allow_space_inventory) is not bool or type(self.allow_all_spaces) is not bool:
            raise ValueError("Invalid inventory policy")
        if type(self.page_size) is not int or not 1 <= self.page_size <= 1000:
            raise ValueError("Invalid page_size")
        if type(self.max_pages) is not int or not 1 <= self.max_pages <= 100:
            raise ValueError("Invalid max_pages")


@dataclass(frozen=True)
class Page:
    items: list = field(repr=False)
    next_token: Optional[str] = field(default=None, repr=False)


class GoogleChat:
    def __init__(self, policy: Policy, runner=subprocess.run, sleeper=time.sleep):
        self.policy, self._runner, self._sleep = policy, runner, sleeper

    def _call(self, resource, params):
        for attempt in range(4):
            try:
                return self._call_once(resource, params)
            except ChatError as exc:
                if str(exc) not in ("TIMEOUT", "RATE_LIMIT", "TRANSIENT") or attempt == 3:
                    raise
                self._sleep(min(2 ** attempt + random.random(), 10))

    def _call_once(self, resource, params):
        # Fixed executable and method: user input never becomes a command or flag.
        import sys
        env = dict(os.environ)
        default_backend = "keyring" if sys.platform == "darwin" else "file"
        backend = os.environ.get("GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND", default_backend)
        project_id = os.environ.get("GOOGLE_WORKSPACE_PROJECT_ID", "qc-harness")
        creds_file = os.environ.get("GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE")
        for name in list(env):
            if name.startswith("GOOGLE_WORKSPACE_") or name == "RUST_LOG":
                env.pop(name)
        env["GOOGLE_WORKSPACE_PROJECT_ID"] = project_id
        env["GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND"] = backend
        if creds_file:
            env["GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE"] = creds_file
        try:
            result = self._runner(
                ["/opt/homebrew/bin/gws", "chat", *resource, "list",
                 "--params", json.dumps(params), "--format", "json"],
                capture_output=True, text=True, timeout=45, env=env, shell=False)
        except subprocess.TimeoutExpired:
            raise ChatError("TIMEOUT") from None
        except OSError:
            raise ChatError("CLI_UNAVAILABLE") from None
        try:
            data = json.loads(result.stdout)
        except (ValueError, TypeError):
            raise ChatError("AUTH" if result.returncode == 2 else "INVALID_RESPONSE") from None
        if not isinstance(data, dict):
            raise ChatError("INVALID_RESPONSE")
        if result.returncode or "error" in data:
            error = data.get("error", {})
            code = error.get("code") if isinstance(error, dict) else None
            category = "TRANSIENT" if isinstance(code, int) and 500 <= code <= 599 else {401: "AUTH", 403: "PERMISSION_OR_API_DISABLED", 429: "RATE_LIMIT"}.get(code)
            raise ChatError(category or {2: "AUTH", 3: "VALIDATION", 4: "DISCOVERY"}.get(result.returncode, "API_ERROR"))
        return data

    def _pages(self, resource, params, key):
        seen = set()
        for _ in range(self.policy.max_pages):
            data = self._call(resource, params)
            items, token = data.get(key, []), data.get("nextPageToken")
            if not isinstance(items, list) or any(not isinstance(i, dict) for i in items):
                raise ChatError("INVALID_RESPONSE")
            if token is not None and not isinstance(token, str):
                raise ChatError("INVALID_RESPONSE")
            if token and token in seen:
                raise ChatError("PAGINATION_CYCLE")
            yield Page(items, token or None)
            if not token:
                return
            seen.add(token)
            params = {**params, "pageToken": token}
        raise ChatError("PAGE_LIMIT_INCOMPLETE")

    def space_pages(self):
        if not self.policy.allow_space_inventory:
            raise ChatError("INVENTORY_NOT_APPROVED")
        # Inventory only requests resource IDs, never display names or other data.
        yield from self._pages(["spaces"], {
            "pageSize": self.policy.page_size,
            "fields": "spaces(name),nextPageToken"}, "spaces")

    def message_pages(self, space, thread=None, after=None, before=None):
        if not isinstance(space, str) or not SPACE.fullmatch(space) or (not self.policy.allow_all_spaces and space not in self.policy.approved_spaces):
            raise ChatError("SPACE_NOT_APPROVED")
        params = {"parent": space, "pageSize": self.policy.page_size,
                  "orderBy": "createTime DESC", "showDeleted": True,
                  "fields": "messages(name,text,createTime,lastUpdateTime,deleteTime,sender(name,type),thread(name),threadReply),nextPageToken"}
        filters = []
        for stamp, op in ((after, ">"), (before, "<")):
            if stamp is not None:
                try:
                    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                    if parsed.tzinfo is None:
                        raise ValueError()
                except (ValueError, TypeError, AttributeError):
                    raise ChatError("INVALID_TIMESTAMP") from None
                filters.append(f'createTime {op} "{parsed.isoformat()}"')
        if thread is not None:
            if not isinstance(thread, str) or not re.fullmatch(re.escape(space) + r"/threads/[A-Za-z0-9_-]+", thread):
                raise ChatError("INVALID_THREAD")
            filters.append("thread.name = " + thread)
        if filters:
            params["filter"] = " AND ".join(filters)
        yield from self._pages(["spaces", "messages"], params, "messages")
