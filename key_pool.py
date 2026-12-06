from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from typing import Callable, Iterable, Mapping


def mask_api_key(key: str) -> str:
    """Return a safe masked representation showing only the last 4 characters."""
    cleaned = key.strip()
    if len(cleaned) <= 4:
        return "***"
    return f"***{cleaned[-4:]}"


def load_api_keys(
    explicit_keys: Iterable[str] | str | None = None,
    env: Mapping[str, str] | None = None,
) -> list[str]:
    """Load and deduplicate Gemini API keys while preserving priority order.

    Discovery order:
      1. ``explicit_keys`` (iterable or comma/newline-separated string)
      2. ``GEMINI_API_KEYS`` (comma/newline/semicolon-separated)
      3. Numbered ``GEMINI_API_KEY_1``, ``GEMINI_API_KEY_2``, ...
      4. Single ``GEMINI_API_KEY`` fallback
    """
    source_env = os.environ if env is None else env
    raw_candidates: list[str] = []

    if explicit_keys is not None:
        if isinstance(explicit_keys, str):
            raw_candidates.extend(re.split(r"[\s,;]+", explicit_keys))
        else:
            for item in explicit_keys:
                if item:
                    raw_candidates.extend(re.split(r"[\s,;]+", str(item)))

    multi_env = source_env.get("GEMINI_API_KEYS", "")
    if multi_env:
        raw_candidates.extend(re.split(r"[\s,;]+", multi_env))

    numbered: list[tuple[int, str]] = []
    for k, v in source_env.items():
        m = re.fullmatch(r"GEMINI_API_KEY_(\d+)", k)
        if m and v and v.strip():
            numbered.append((int(m.group(1)), v.strip()))
    for _, val in sorted(numbered, key=lambda pair: pair[0]):
        raw_candidates.append(val)

    single_env = source_env.get("GEMINI_API_KEY", "")
    if single_env:
        raw_candidates.append(single_env)

    deduped: list[str] = []
    seen: set[str] = set()
    for candidate in raw_candidates:
        cleaned = candidate.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            deduped.append(cleaned)
    return deduped


@dataclass
class ApiKeyState:
    """Mutable usage and cooldown state for one Gemini API key."""

    index: int
    api_key: str
    ready_at: float = 0.0
    last_used_at: float = -1.0
    requests_made: int = 0
    rate_limits_hit: int = 0

    @property
    def label(self) -> str:
        return f"key#{self.index} ({mask_api_key(self.api_key)})"


class ApiKeyPool:
    """Cooldown-aware round-robin / least-recently-used Gemini API key pool."""

    def __init__(
        self,
        keys: Iterable[str],
        cooldown_seconds: float = 65.0,
        chunk_delay_seconds: float = 62.0,
        time_fn: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
        log_fn: Callable[[str], None] = print,
    ) -> None:
        key_list = [k.strip() for k in keys if k and k.strip()]
        if not key_list:
            raise ValueError(
                "No Gemini API keys found. Set GEMINI_API_KEYS, GEMINI_API_KEY_1..N, "
                "GEMINI_API_KEY, or pass --keys."
            )
        self._states = [ApiKeyState(index=i + 1, api_key=k) for i, k in enumerate(key_list)]
        self.cooldown_seconds = max(0.0, cooldown_seconds)
        self.chunk_delay_seconds = max(0.0, chunk_delay_seconds)
        self._time = time_fn
        self._sleep = sleep_fn
        self._log = log_fn

    @property
    def size(self) -> int:
        return len(self._states)

    @property
    def states(self) -> tuple[ApiKeyState, ...]:
        return tuple(self._states)

    def acquire(self) -> ApiKeyState:
        """Return an immediately ready key, or sleep until the earliest key cools down."""
        now = self._time()
        ready = [s for s in self._states if s.ready_at <= now]
        if not ready:
            earliest = min(self._states, key=lambda s: (s.ready_at, s.last_used_at, s.index))
            wait_s = max(0.0, earliest.ready_at - now)
            if wait_s > 0:
                self._log(
                    f"All {self.size} API key(s) cooling down; waiting {wait_s:.1f}s for {earliest.label}..."
                )
                self._sleep(wait_s)
            now = self._time()
            ready = [s for s in self._states if s.ready_at <= now] or [earliest]

        # Prefer least-recently-used key (fresh unused keys first, then oldest last_used_at)
        chosen = min(ready, key=lambda s: (s.last_used_at, s.index))
        return chosen

    def mark_success(self, state: ApiKeyState) -> None:
        """Record a successful request and apply per-key spacing before its next reuse."""
        now = self._time()
        state.requests_made += 1
        state.last_used_at = now
        if self.chunk_delay_seconds > 0:
            state.ready_at = now + self.chunk_delay_seconds

    def mark_rate_limited(self, state: ApiKeyState) -> None:
        """Put a rate-limited key into cooldown so subsequent calls rotate immediately."""
        now = self._time()
        state.rate_limits_hit += 1
        state.last_used_at = now
        state.ready_at = max(state.ready_at, now + self.cooldown_seconds)

    def summary(self) -> str:
        """Return a safe usage summary string without exposing raw keys."""
        parts = [
            f"{s.label}: {s.requests_made} ok, {s.rate_limits_hit} 429s"
            for s in self._states
        ]
        return " | ".join(parts)
