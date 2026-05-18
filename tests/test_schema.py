"""schema.py のテスト. 決定論ゾーンの最重要モジュールなので厚めに."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from slide_toil.schema import CompareBlock, Deck, Slide, SlideImage


def _base_slide(**overrides) -> dict:
    base = {
        "index": 1,
        "layout": "content",
        "title": "テスト",
        "bullets": ["a", "b"],
        "speaker_notes": "notes",
        "duration_seconds": 30,
    }
    base.update(overrides)
    return base


def test_minimal_deck_valid():
    deck = Deck(
        title="T",
        subtitle="S",
        presenter="me",
        slides=[Slide(**_base_slide())],
    )
    assert deck.total_seconds == 30


def test_index_must_be_sequential():
    with pytest.raises(ValidationError):
        Deck(
            title="T",
            subtitle="S",
            presenter="me",
            slides=[Slide(**_base_slide(index=2))],
        )


def test_table_layout_requires_table():
    with pytest.raises(ValidationError):
        Slide(**_base_slide(layout="table"))


def test_compare_layout_requires_compare():
    with pytest.raises(ValidationError):
        Slide(**_base_slide(layout="compare"))


def test_compare_valid():
    s = Slide(
        **_base_slide(
            layout="compare",
            compare=CompareBlock(
                left_title="L", left=["a"], right_title="R", right=["b"]
            ).model_dump(),
        )
    )
    assert s.compare is not None
    assert s.compare.left == ["a"]


def test_table_min_rows():
    with pytest.raises(ValidationError):
        Slide(**_base_slide(layout="table", table=[["only-one-row"]]))


def test_image_prompt_min_length():
    with pytest.raises(ValidationError):
        SlideImage(prompt="short")


def test_budget_too_long():
    deck = Deck(
        title="T",
        subtitle="S",
        presenter="me",
        slides=[Slide(**_base_slide(index=i, duration_seconds=180)) for i in range(1, 5)],
    )
    with pytest.raises(ValueError, match="想定時間オーバー"):
        deck.assert_within_budget(max_seconds=600, tolerance=30)


def test_budget_too_short():
    deck = Deck(
        title="T",
        subtitle="S",
        presenter="me",
        slides=[Slide(**_base_slide(duration_seconds=30))],
    )
    with pytest.raises(ValueError, match="想定時間不足"):
        deck.assert_within_budget(max_seconds=600, tolerance=30)


def test_real_slides_json_validates():
    """docs/slides.json が実際に正しく検証されることを担保."""
    repo_root = Path(__file__).resolve().parents[1]
    raw = json.loads((repo_root / "docs" / "slides.json").read_text(encoding="utf-8"))
    deck = Deck.model_validate(raw)
    deck.assert_within_budget(max_seconds=600, tolerance=30)
    assert len(deck.slides) >= 10
