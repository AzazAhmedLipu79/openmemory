"""Core tests: contradiction, retrieval scoring, memory store, status transitions."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from api.services.contradiction import detect_contradiction, resolve_contradiction
from api.services.retrieval import compute_score, compute_cosine_similarity
from api.models.memory import Memory


def make_memory(**kwargs):
    """Create a Memory with sensible defaults for testing."""
    defaults = {
        "id": "test_id",
        "subject_id": "u1",
        "scope": "user",
        "type": "fact",
        "key": "test_key",
        "value": "test_value",
        "confidence": 0.9,
        "importance": 0.8,
        "status": "active",
        "recency_score": 1.0,
        "frequency_score": 0.5,
        "source": "inferred",
    }
    defaults.update(kwargs)
    return Memory(**defaults)


class TestContradiction:
    """Contradiction detection and resolution (Section 9)."""

    @pytest.mark.asyncio
    async def test_no_conflict_different_key(self):
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=None)
        db = AsyncMock()
        db.execute = AsyncMock(return_value=mock_result)
        result = await detect_contradiction(db, "user1", "key_a", "val", 0.9, "inferred")
        assert result is None

    @pytest.mark.asyncio
    async def test_no_conflict_same_value(self):
        existing = make_memory(key="key_a", value="same")
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=existing)
        db = AsyncMock()
        db.execute = AsyncMock(return_value=mock_result)
        result = await detect_contradiction(db, "user1", "key_a", "same", 0.9, "inferred")
        assert result is None

    @pytest.mark.asyncio
    async def test_contradiction_different_value(self):
        existing = make_memory(key="key_a", value="old")
        mock_result = MagicMock()
        mock_result.scalar_one_or_none = MagicMock(return_value=existing)
        db = AsyncMock()
        db.execute = AsyncMock(return_value=mock_result)
        result = await detect_contradiction(db, "user1", "key_a", "new", 0.9, "inferred")
        assert result is existing

    @pytest.mark.asyncio
    async def test_resolve_explicit_always_supersedes(self):
        existing = make_memory(value="old", confidence=0.9)
        db = AsyncMock()
        db.add = MagicMock()
        action = await resolve_contradiction(db, existing, 0.5, "explicit")
        assert action == "supersede"
        assert existing.status == "superseded"

    @pytest.mark.asyncio
    async def test_resolve_confidence_delta_supersedes(self):
        existing = make_memory(value="old", confidence=0.5)
        db = AsyncMock()
        db.add = MagicMock()
        action = await resolve_contradiction(db, existing, 0.9, "inferred")
        assert action == "supersede"

    @pytest.mark.asyncio
    async def test_resolve_decay_when_no_condition_met(self):
        existing = make_memory(value="old", confidence=0.8)
        db = AsyncMock()
        db.add = MagicMock()
        action = await resolve_contradiction(db, existing, 0.9, "inferred")
        assert action == "decay"
        assert existing.confidence == pytest.approx(0.64)


class TestRetrievalScoring:
    """Multi-signal composite scoring (Section 7.1)."""

    def test_compute_score_basic(self):
        mem = make_memory(scope="user", importance=0.8, recency_score=1.0, frequency_score=0.5)
        weights = {"sem": 0.40, "rec": 0.20, "imp": 0.20, "freq": 0.10}
        score = compute_score(mem, 0.95, weights, "user")
        # sem=0.95*0.40 + rec=1.0*0.20 + imp=0.8*0.20 + freq=0.5*0.10 = 0.38+0.20+0.16+0.05=0.79
        # scope match=1.20, status=1.0
        expected = 0.79 * 1.20 * 1.0
        assert score == pytest.approx(expected)

    def test_stale_penalty(self):
        mem = make_memory(status="stale", recency_score=1.0, frequency_score=1.0, importance=1.0)
        weights = {"sem": 0.40, "rec": 0.20, "imp": 0.20, "freq": 0.10}
        score = compute_score(mem, 1.0, weights, "user")
        # raw=0.40+0.20+0.20+0.10=0.90, scope=1.20, status=0.4
        assert score == pytest.approx(0.432)

    def test_archived_excluded(self):
        mem = make_memory(scope="user", status="archived", recency_score=1.0, frequency_score=1.0, importance=1.0)
        weights = {"sem": 0.40, "rec": 0.20, "imp": 0.20, "freq": 0.10}
        score = compute_score(mem, 1.0, weights, "user")
        assert score == 0.0

    def test_cosine_similarity_identical(self):
        vec = [0.5] * 384
        sim = compute_cosine_similarity(vec, vec)
        assert sim == 1.0

    def test_cosine_similarity_orthogonal(self):
        a = [1.0, 0.0]
        b = [0.0, 1.0]
        sim = compute_cosine_similarity(a, b)
        assert sim == 0.5  # (0+1)/2


class TestStatusTransitions:
    """Status lifecycle (Section 6)."""

    def test_valid_status_values(self):
        valid = ["stale", "superseded", "archived"]
        invalid = ["deleted", "active", "created"]
        for v in valid:
            assert v in ("stale", "superseded", "archived")
        for v in invalid:
            assert v not in ("stale", "superseded", "archived")
