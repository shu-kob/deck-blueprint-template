"""slides.py の純粋部分 (リクエスト生成) を検証. API は叩かない."""

from __future__ import annotations

from slide_toil.schema import CompareBlock, Deck, Slide, SlideImage
from slide_toil.slides import _slide_requests


def _page() -> str:
    return "page_1"


def test_title_layout_requests():
    s = Slide(
        index=1,
        layout="title",
        title="タイトル",
        subtitle="サブ",
        bullets=["author"],
        duration_seconds=30,
    )
    reqs = _slide_requests(s, _page(), image_url=None)
    # createShape ×3 (title, subtitle, footer) + insertText ×3 + style 系
    create_shapes = [r for r in reqs if "createShape" in r]
    assert len(create_shapes) == 3


def test_content_layout_with_image_uses_left_box():
    s = Slide(
        index=2,
        layout="content",
        title="t",
        bullets=["a", "b"],
        image=SlideImage(prompt="some prompt for testing"),
        duration_seconds=30,
    )
    reqs = _slide_requests(s, _page(), image_url="https://example.com/x.png")
    images = [r for r in reqs if "createImage" in r]
    assert len(images) == 1
    assert images[0]["createImage"]["url"] == "https://example.com/x.png"


def test_content_layout_without_image_uses_full_box():
    s = Slide(
        index=3,
        layout="content",
        title="t",
        bullets=["a"],
        duration_seconds=30,
    )
    reqs = _slide_requests(s, _page(), image_url=None)
    assert not any("createImage" in r for r in reqs)


def test_table_layout_emits_create_table_and_inserts():
    s = Slide(
        index=4,
        layout="table",
        title="t",
        table=[["h1", "h2"], ["a", "b"], ["c", "d"]],
        duration_seconds=30,
    )
    reqs = _slide_requests(s, _page(), image_url=None)
    creates = [r for r in reqs if "createTable" in r]
    assert len(creates) == 1
    assert creates[0]["createTable"]["rows"] == 3
    assert creates[0]["createTable"]["columns"] == 2
    inserts = [
        r for r in reqs if "insertText" in r and "cellLocation" in r["insertText"]
    ]
    assert len(inserts) == 6  # 全セルに 1 件ずつ


def test_compare_layout_emits_four_shapes():
    s = Slide(
        index=5,
        layout="compare",
        title="t",
        compare=CompareBlock(left_title="L", left=["a"], right_title="R", right=["b"]),
        duration_seconds=30,
    )
    reqs = _slide_requests(s, _page(), image_url=None)
    create_shapes = [r for r in reqs if "createShape" in r]
    # title + left_title + left_body + right_title + right_body = 5
    assert len(create_shapes) == 5


def test_thanks_layout():
    s = Slide(
        index=6,
        layout="thanks",
        title="Thanks",
        bullets=["link 1", "link 2"],
        duration_seconds=10,
    )
    reqs = _slide_requests(s, _page(), image_url=None)
    create_shapes = [r for r in reqs if "createShape" in r]
    # title + body
    assert len(create_shapes) == 2


def test_deck_total_seconds_from_json():
    deck = Deck(
        title="T",
        subtitle="S",
        presenter="me",
        slides=[
            Slide(index=1, layout="title", title="t", duration_seconds=30),
            Slide(index=2, layout="content", title="t", bullets=["a"], duration_seconds=60),
        ],
    )
    assert deck.total_seconds == 90
