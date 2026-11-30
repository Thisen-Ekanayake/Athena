"""Which map a query is about (athena.evolution.search._vote): a map wins on its own papers, not ones it took in."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from athena.core.models import EvoPaper, EvoTopic, EvoTopicPaper
from athena.evolution import search


@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (EvoTopic, EvoPaper, EvoTopicPaper):
        model.__table__.create(engine)
    with sessionmaker(bind=engine)() as s:
        yield s


def _map(session, slug: str, relevances: list[float | None]) -> dict:
    """A ready map whose papers have these relevance scores (None: no score); returns {paper id: 0.8}."""
    tid = uuid4()
    session.execute(EvoTopic.__table__.insert().values(id=tid, slug=slug, name=slug, status="ready", config={},
                                                       aliases=None, seeds=[],
                                                       built_at=datetime(2026, 10, 1, tzinfo=timezone.utc)))
    weights = {}
    for i, rel in enumerate(relevances):
        pid = uuid4()
        session.execute(EvoPaper.__table__.insert().values(
            id=pid, openalex_id=f"W{slug}{i}", title=f"{slug} {i}", year=2020, authors=[], authorships=[],
            merged_ids=None, extra={}))
        session.add(EvoTopicPaper(id=uuid4(), topic_id=tid, paper_id=pid, kind="method",
                                  score_detail={} if rel is None else {"relevance": rel}))
        weights[pid] = 0.8
    session.commit()
    return weights


def test_a_map_does_not_win_on_papers_its_own_keywords_call_off_topic(session):
    """29 federated learning papers in the embodied-navigation robustness map, 3 of them relevant to it."""
    weights = _map(session, "robustness-of-embodied-navigation", [0.0] * 26 + [1.0] * 3)
    topic, ranking = search._vote(session, weights)
    assert topic is None and ranking[0]["papers"] == 29 and ranking[0]["on_topic"] == 3


def test_a_map_wins_on_its_own_papers(session):
    weights = _map(session, "peft", [1.0] * 6 + [0.0] * 10 + [0.5] * 2)
    topic, _ = search._vote(session, weights)
    assert topic is not None and topic.slug == "peft"


def test_papers_without_a_relevance_score_count_as_the_maps_own(session):
    weights = _map(session, "curated", [None] * 8)
    topic, _ = search._vote(session, weights)
    assert topic is not None and topic.slug == "curated"
