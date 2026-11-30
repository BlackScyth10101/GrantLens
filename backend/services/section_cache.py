"""
Granular Section-Level SHA-256 Cache & Invalidation Service.

Caches AI section evaluations keyed strictly by:
    SHA-256(normalized(solicitation_id) | normalized(section_name) | section_text_hash)

Invalidating a rewritten section evicts ONLY that section's cache entry while
preserving all untouched sections and other solicitations.
"""

import hashlib
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field


def normalize_identifier(value: str) -> str:
    """Normalize solicitation or section identifiers for deterministic cache keys."""
    return (value or "").strip().lower()


def compute_text_sha256(section_text: str) -> str:
    """Compute canonical SHA-256 hex digest of section narrative text."""
    normalized = (section_text or "").replace("\r\n", "\n").strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def build_section_cache_key(
    solicitation_id: str,
    section_name: str,
    section_text: Optional[str] = None,
    *,
    section_text_hash: Optional[str] = None,
) -> str:
    """
    Derive deterministic SHA-256 cache key from:
        solicitation_id + section_name + section_text_hash
    """
    text_hash = (
        section_text_hash
        if section_text_hash is not None
        else compute_text_sha256(section_text or "")
    )
    composite = f"{normalize_identifier(solicitation_id)}|{normalize_identifier(section_name)}|{text_hash}"
    return hashlib.sha256(composite.encode("utf-8")).hexdigest()


class SectionCacheEntry(BaseModel):
    """Cached evaluation payload for a single proposal section."""

    cache_key: str
    solicitation_id: str
    section_name: str
    section_text_hash: str
    evaluation: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: Optional[datetime] = None


class SectionCacheService:
    """
    Thread-safe in-memory granular section cache keyed by SHA-256 composite keys.
    Tracks hit/miss/invalidation telemetry and supports selective per-section eviction.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._store: dict[str, SectionCacheEntry] = {}
        self._section_index: dict[tuple[str, str], set[str]] = {}
        self._hits: int = 0
        self._misses: int = 0
        self._invalidations: int = 0

    @staticmethod
    def _is_expired(entry: SectionCacheEntry) -> bool:
        return (
            entry.expires_at is not None
            and datetime.now(timezone.utc) >= entry.expires_at
        )

    def _evict_key(self, cache_key: str) -> bool:
        entry = self._store.pop(cache_key, None)
        if entry is None:
            return False
        idx_key = (
            normalize_identifier(entry.solicitation_id),
            normalize_identifier(entry.section_name),
        )
        bucket = self._section_index.get(idx_key)
        if bucket is not None:
            bucket.discard(cache_key)
            if not bucket:
                self._section_index.pop(idx_key, None)
        return True

    def get(
        self,
        solicitation_id: str,
        section_name: str,
        section_text: Optional[str] = None,
        *,
        section_text_hash: Optional[str] = None,
    ) -> Optional[SectionCacheEntry]:
        """Look up a cached evaluation by solicitation, section name, and text/hash."""
        cache_key = build_section_cache_key(
            solicitation_id,
            section_name,
            section_text,
            section_text_hash=section_text_hash,
        )
        with self._lock:
            entry = self._store.get(cache_key)
            if entry is None:
                self._misses += 1
                return None
            if self._is_expired(entry):
                self._evict_key(cache_key)
                self._misses += 1
                return None
            self._hits += 1
            return entry

    def get_by_key(self, cache_key: str) -> Optional[SectionCacheEntry]:
        """Retrieve a cached entry directly by its SHA-256 cache key."""
        with self._lock:
            entry = self._store.get(cache_key)
            if entry is None:
                self._misses += 1
                return None
            if self._is_expired(entry):
                self._evict_key(cache_key)
                self._misses += 1
                return None
            self._hits += 1
            return entry

    def set(
        self,
        solicitation_id: str,
        section_name: str,
        section_text: str,
        evaluation: dict[str, Any],
        *,
        ttl_seconds: Optional[int] = 86400,
    ) -> SectionCacheEntry:
        """Store or update a section evaluation under its SHA-256 cache key."""
        text_hash = compute_text_sha256(section_text)
        cache_key = build_section_cache_key(
            solicitation_id,
            section_name,
            section_text_hash=text_hash,
        )
        now = datetime.now(timezone.utc)
        expires_at = (
            now + timedelta(seconds=ttl_seconds) if ttl_seconds is not None else None
        )
        entry = SectionCacheEntry(
            cache_key=cache_key,
            solicitation_id=solicitation_id,
            section_name=section_name,
            section_text_hash=text_hash,
            evaluation=dict(evaluation),
            created_at=now,
            expires_at=expires_at,
        )
        idx_key = (
            normalize_identifier(solicitation_id),
            normalize_identifier(section_name),
        )
        with self._lock:
            self._store[cache_key] = entry
            self._section_index.setdefault(idx_key, set()).add(cache_key)
        return entry

    def invalidate_section(
        self,
        solicitation_id: str,
        section_name: str,
        section_text: Optional[str] = None,
        *,
        section_text_hash: Optional[str] = None,
    ) -> list[str]:
        """
        Invalidate ONLY the targeted section's SHA-256 cache entry (or all cached
        revisions of that single section when text/hash is omitted).
        Other sections and solicitations remain completely intact.
        """
        with self._lock:
            if section_text is not None or section_text_hash is not None:
                cache_key = build_section_cache_key(
                    solicitation_id,
                    section_name,
                    section_text,
                    section_text_hash=section_text_hash,
                )
                if self._evict_key(cache_key):
                    self._invalidations += 1
                    return [cache_key]
                return []

            idx_key = (
                normalize_identifier(solicitation_id),
                normalize_identifier(section_name),
            )
            keys_to_evict = sorted(self._section_index.get(idx_key, set()))
            removed: list[str] = []
            for key in keys_to_evict:
                if self._evict_key(key):
                    self._invalidations += 1
                    removed.append(key)
            return removed

    def has_key(self, cache_key: str) -> bool:
        """Check whether an unexpired entry exists for the given cache key."""
        with self._lock:
            entry = self._store.get(cache_key)
            if entry is None:
                return False
            if self._is_expired(entry):
                self._evict_key(cache_key)
                return False
            return True

    def list_keys(self, solicitation_id: Optional[str] = None) -> list[str]:
        """Return active cache keys, optionally filtered by solicitation_id."""
        norm_sol = (
            normalize_identifier(solicitation_id)
            if solicitation_id is not None
            else None
        )
        with self._lock:
            expired_keys = [
                k for k, v in self._store.items() if self._is_expired(v)
            ]
            for k in expired_keys:
                self._evict_key(k)

            if norm_sol is None:
                return sorted(self._store.keys())
            return sorted(
                k
                for k, v in self._store.items()
                if normalize_identifier(v.solicitation_id) == norm_sol
            )

    def stats(self) -> dict[str, int]:
        """Return cache telemetry counters."""
        with self._lock:
            expired_keys = [
                k for k, v in self._store.items() if self._is_expired(v)
            ]
            for k in expired_keys:
                self._evict_key(k)
            return {
                "entries": len(self._store),
                "hits": self._hits,
                "misses": self._misses,
                "invalidations": self._invalidations,
            }

    def clear(self) -> None:
        """Clear all cached entries and reset telemetry counters."""
        with self._lock:
            self._store.clear()
            self._section_index.clear()
            self._hits = 0
            self._misses = 0
            self._invalidations = 0


section_cache = SectionCacheService()
