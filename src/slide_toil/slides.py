"""Slides API batchUpdate ビルダ (決定論ゾーン).

slides.json をそのまま Google Slides に書き込む.
レイアウトは BLANK + 手動配置の text box で構築 (再現性最優先).
"""

from __future__ import annotations

import logging
from pathlib import Path

from .schema import CompareBlock, Deck, Slide

log = logging.getLogger(__name__)

# 16:9 標準サイズ (10in x 5.625in)
PAGE_W = 9_144_000  # EMU
PAGE_H = 5_143_500  # EMU

MARGIN_X = 457_200  # 0.5in
MARGIN_T = 200_000

# レイアウトプリセット (EMU)
TITLE_BOX = dict(
    translateX=MARGIN_X,
    translateY=int(PAGE_H * 0.10),
    width=PAGE_W - MARGIN_X * 2,
    height=int(PAGE_H * 0.16),
)
SUBTITLE_BOX = dict(
    translateX=MARGIN_X,
    translateY=int(PAGE_H * 0.28),
    width=PAGE_W - MARGIN_X * 2,
    height=int(PAGE_H * 0.10),
)
BODY_LEFT_BOX = dict(
    translateX=MARGIN_X,
    translateY=int(PAGE_H * 0.40),
    width=int(PAGE_W * 0.52),
    height=int(PAGE_H * 0.55),
)
BODY_FULL_BOX = dict(
    translateX=MARGIN_X,
    translateY=int(PAGE_H * 0.40),
    width=PAGE_W - MARGIN_X * 2,
    height=int(PAGE_H * 0.55),
)
IMAGE_BOX = dict(
    translateX=int(PAGE_W * 0.58),
    translateY=int(PAGE_H * 0.40),
    width=int(PAGE_W * 0.38),
    height=int(PAGE_H * 0.55),
)
COMPARE_LEFT_TITLE = dict(
    translateX=MARGIN_X,
    translateY=int(PAGE_H * 0.30),
    width=int(PAGE_W * 0.47) - MARGIN_X,
    height=int(PAGE_H * 0.08),
)
COMPARE_LEFT_BODY = dict(
    translateX=MARGIN_X,
    translateY=int(PAGE_H * 0.40),
    width=int(PAGE_W * 0.47) - MARGIN_X,
    height=int(PAGE_H * 0.55),
)
COMPARE_RIGHT_TITLE = dict(
    translateX=int(PAGE_W * 0.50),
    translateY=int(PAGE_H * 0.30),
    width=int(PAGE_W * 0.47) - MARGIN_X,
    height=int(PAGE_H * 0.08),
)
COMPARE_RIGHT_BODY = dict(
    translateX=int(PAGE_W * 0.50),
    translateY=int(PAGE_H * 0.40),
    width=int(PAGE_W * 0.47) - MARGIN_X,
    height=int(PAGE_H * 0.55),
)
TABLE_BOX_TOP = int(PAGE_H * 0.36)


def _emu_to_unit(emu: int) -> dict:
    return {"magnitude": emu, "unit": "EMU"}


def _id(slide_index: int, suffix: str) -> str:
    return f"s{slide_index:02d}_{suffix}"


def _create_textbox_requests(
    object_id: str,
    page_id: str,
    box: dict,
    text: str,
    *,
    font_size: int | None = None,
    bold: bool = False,
    align: str | None = None,
) -> list[dict]:
    """テキストボックス作成 + テキスト挿入 + (任意) スタイル指定."""
    requests: list[dict] = [
        {
            "createShape": {
                "objectId": object_id,
                "shapeType": "TEXT_BOX",
                "elementProperties": {
                    "pageObjectId": page_id,
                    "size": {
                        "width": _emu_to_unit(box["width"]),
                        "height": _emu_to_unit(box["height"]),
                    },
                    "transform": {
                        "scaleX": 1,
                        "scaleY": 1,
                        "translateX": box["translateX"],
                        "translateY": box["translateY"],
                        "unit": "EMU",
                    },
                },
            }
        }
    ]
    if text:
        requests.append(
            {"insertText": {"objectId": object_id, "text": text, "insertionIndex": 0}}
        )
        if font_size or bold:
            style: dict = {}
            fields: list[str] = []
            if font_size:
                style["fontSize"] = {"magnitude": font_size, "unit": "PT"}
                fields.append("fontSize")
            if bold:
                style["bold"] = True
                fields.append("bold")
            requests.append(
                {
                    "updateTextStyle": {
                        "objectId": object_id,
                        "style": style,
                        "fields": ",".join(fields),
                        "textRange": {"type": "ALL"},
                    }
                }
            )
        if align:
            requests.append(
                {
                    "updateParagraphStyle": {
                        "objectId": object_id,
                        "style": {"alignment": align},
                        "fields": "alignment",
                        "textRange": {"type": "ALL"},
                    }
                }
            )
    return requests


def _bullets_text(items: list[str]) -> str:
    return "\n".join(items)


def _bullet_style_requests(object_id: str) -> list[dict]:
    return [
        {
            "createParagraphBullets": {
                "objectId": object_id,
                "textRange": {"type": "ALL"},
                "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE",
            }
        }
    ]


def _create_image_request(object_id: str, page_id: str, url: str) -> dict:
    return {
        "createImage": {
            "objectId": object_id,
            "url": url,
            "elementProperties": {
                "pageObjectId": page_id,
                "size": {
                    "width": _emu_to_unit(IMAGE_BOX["width"]),
                    "height": _emu_to_unit(IMAGE_BOX["height"]),
                },
                "transform": {
                    "scaleX": 1,
                    "scaleY": 1,
                    "translateX": IMAGE_BOX["translateX"],
                    "translateY": IMAGE_BOX["translateY"],
                    "unit": "EMU",
                },
            },
        }
    }


def _table_requests(
    slide_index: int, page_id: str, table: list[list[str]]
) -> list[dict]:
    rows = len(table)
    cols = max(len(r) for r in table)
    table_id = _id(slide_index, "table")
    table_w = PAGE_W - MARGIN_X * 2
    table_h = int(PAGE_H * 0.55)
    requests: list[dict] = [
        {
            "createTable": {
                "objectId": table_id,
                "elementProperties": {
                    "pageObjectId": page_id,
                    "size": {
                        "width": _emu_to_unit(table_w),
                        "height": _emu_to_unit(table_h),
                    },
                    "transform": {
                        "scaleX": 1,
                        "scaleY": 1,
                        "translateX": MARGIN_X,
                        "translateY": TABLE_BOX_TOP,
                        "unit": "EMU",
                    },
                },
                "rows": rows,
                "columns": cols,
            }
        }
    ]
    # 各セルに文字を埋める (作成直後はセル内 textRange に空テキスト)
    for r, row in enumerate(table):
        for c, cell in enumerate(row):
            if not cell:
                continue
            requests.append(
                {
                    "insertText": {
                        "objectId": table_id,
                        "cellLocation": {"rowIndex": r, "columnIndex": c},
                        "text": cell,
                        "insertionIndex": 0,
                    }
                }
            )
    # ヘッダ行を太字
    for c in range(cols):
        requests.append(
            {
                "updateTextStyle": {
                    "objectId": table_id,
                    "cellLocation": {"rowIndex": 0, "columnIndex": c},
                    "style": {"bold": True},
                    "fields": "bold",
                    "textRange": {"type": "ALL"},
                }
            }
        )
    return requests


def _slide_requests(slide: Slide, page_id: str, image_url: str | None) -> list[dict]:
    layout = slide.layout
    reqs: list[dict] = []

    if layout == "title":
        reqs += _create_textbox_requests(
            _id(slide.index, "title"),
            page_id,
            dict(
                translateX=MARGIN_X,
                translateY=int(PAGE_H * 0.30),
                width=PAGE_W - MARGIN_X * 2,
                height=int(PAGE_H * 0.20),
            ),
            slide.title,
            font_size=44,
            bold=True,
            align="CENTER",
        )
        if slide.subtitle:
            reqs += _create_textbox_requests(
                _id(slide.index, "subtitle"),
                page_id,
                dict(
                    translateX=MARGIN_X,
                    translateY=int(PAGE_H * 0.52),
                    width=PAGE_W - MARGIN_X * 2,
                    height=int(PAGE_H * 0.10),
                ),
                slide.subtitle,
                font_size=24,
                align="CENTER",
            )
        if slide.bullets:
            reqs += _create_textbox_requests(
                _id(slide.index, "footer"),
                page_id,
                dict(
                    translateX=MARGIN_X,
                    translateY=int(PAGE_H * 0.82),
                    width=PAGE_W - MARGIN_X * 2,
                    height=int(PAGE_H * 0.10),
                ),
                " / ".join(slide.bullets),
                font_size=16,
                align="CENTER",
            )
        return reqs

    if layout == "thanks":
        reqs += _create_textbox_requests(
            _id(slide.index, "title"),
            page_id,
            dict(
                translateX=MARGIN_X,
                translateY=int(PAGE_H * 0.20),
                width=PAGE_W - MARGIN_X * 2,
                height=int(PAGE_H * 0.20),
            ),
            slide.title,
            font_size=48,
            bold=True,
            align="CENTER",
        )
        if slide.bullets:
            body_id = _id(slide.index, "body")
            reqs += _create_textbox_requests(
                body_id,
                page_id,
                dict(
                    translateX=MARGIN_X,
                    translateY=int(PAGE_H * 0.48),
                    width=PAGE_W - MARGIN_X * 2,
                    height=int(PAGE_H * 0.40),
                ),
                _bullets_text(slide.bullets),
                font_size=18,
                align="CENTER",
            )
        return reqs

    # title 行
    reqs += _create_textbox_requests(
        _id(slide.index, "title"),
        page_id,
        TITLE_BOX,
        slide.title,
        font_size=32,
        bold=True,
    )
    if slide.subtitle:
        reqs += _create_textbox_requests(
            _id(slide.index, "subtitle"),
            page_id,
            SUBTITLE_BOX,
            slide.subtitle,
            font_size=18,
        )

    if layout == "content":
        body_box = BODY_LEFT_BOX if image_url else BODY_FULL_BOX
        body_id = _id(slide.index, "body")
        reqs += _create_textbox_requests(
            body_id,
            page_id,
            body_box,
            _bullets_text(slide.bullets),
            font_size=18,
        )
        if slide.bullets:
            reqs += _bullet_style_requests(body_id)

    if layout == "table" and slide.table:
        reqs += _table_requests(slide.index, page_id, slide.table)

    if layout == "compare" and slide.compare:
        cmp: CompareBlock = slide.compare
        reqs += _create_textbox_requests(
            _id(slide.index, "lh"),
            page_id,
            COMPARE_LEFT_TITLE,
            cmp.left_title,
            font_size=20,
            bold=True,
        )
        left_id = _id(slide.index, "lb")
        reqs += _create_textbox_requests(
            left_id, page_id, COMPARE_LEFT_BODY, _bullets_text(cmp.left), font_size=16
        )
        if cmp.left:
            reqs += _bullet_style_requests(left_id)
        reqs += _create_textbox_requests(
            _id(slide.index, "rh"),
            page_id,
            COMPARE_RIGHT_TITLE,
            cmp.right_title,
            font_size=20,
            bold=True,
        )
        right_id = _id(slide.index, "rb")
        reqs += _create_textbox_requests(
            right_id, page_id, COMPARE_RIGHT_BODY, _bullets_text(cmp.right), font_size=16
        )
        if cmp.right:
            reqs += _bullet_style_requests(right_id)

    if image_url and layout != "table" and layout != "compare":
        reqs.append(_create_image_request(_id(slide.index, "img"), page_id, image_url))

    return reqs


def reset_presentation(presentation_id: str) -> None:
    """既存スライドを全削除し、空の状態に戻す."""
    from .auth import get_slides_service

    service = get_slides_service()
    pres = service.presentations().get(presentationId=presentation_id).execute()
    slides = pres.get("slides", [])
    if not slides:
        return
    # 1枚は残さないと API がエラーになる場合があるので、最後のスライドだけ残し他を削除 → 後で再構築
    delete_reqs = [
        {"deleteObject": {"objectId": s["objectId"]}} for s in slides[:-1]
    ]
    # 残った最後のスライドの中身を削除
    last = slides[-1]
    for elem in last.get("pageElements", []) or []:
        delete_reqs.append({"deleteObject": {"objectId": elem["objectId"]}})
    if delete_reqs:
        service.presentations().batchUpdate(
            presentationId=presentation_id, body={"requests": delete_reqs}
        ).execute()
    # ここで残っているのは「空の1枚目」.後でこの ID を全 createSlide の前に削除する.


def build_presentation(
    deck: Deck,
    presentation_id: str,
    images: dict[int, str] | None = None,
    *,
    dry_run: bool = False,
) -> list[dict]:
    """Deck を Google Slides に書き込む.

    images: {slide.index: 公開URL} の辞書. None なら画像は挿入しない.
    返り値: 実行した(あるいは dry-run なら出力した) requests のリスト.
    """
    images = images or {}
    if dry_run:
        service = None
    else:
        from .auth import get_slides_service

        service = get_slides_service()

    if not dry_run:
        reset_presentation(presentation_id)

    # createSlide リクエストを一括で投げ、その後コンテンツを入れる
    create_reqs: list[dict] = []
    for slide in deck.slides:
        page_id = _id(slide.index, "page")
        create_reqs.append(
            {
                "createSlide": {
                    "objectId": page_id,
                    "insertionIndex": slide.index,  # 1-indexed; placeholder 1枚目の後に積む
                    "slideLayoutReference": {"predefinedLayout": "BLANK"},
                }
            }
        )

    log.info("creating %d slides...", len(deck.slides))
    if not dry_run:
        service.presentations().batchUpdate(
            presentationId=presentation_id, body={"requests": create_reqs}
        ).execute()

    # 残っていた「空の1枚目」を削除
    if not dry_run:
        pres = service.presentations().get(presentationId=presentation_id).execute()
        first_id = pres["slides"][0]["objectId"]
        # 自分達が作った最初のスライドは index 1 = "s01_page" の想定
        if first_id != _id(deck.slides[0].index, "page"):
            service.presentations().batchUpdate(
                presentationId=presentation_id,
                body={"requests": [{"deleteObject": {"objectId": first_id}}]},
            ).execute()

    # コンテンツ挿入
    content_reqs: list[dict] = []
    for slide in deck.slides:
        page_id = _id(slide.index, "page")
        content_reqs.extend(
            _slide_requests(slide, page_id, images.get(slide.index))
        )

    if dry_run:
        all_reqs = create_reqs + content_reqs
        log.info("[dry-run] total %d requests", len(all_reqs))
        return all_reqs

    # API は 1 batchUpdate あたり大きすぎると失敗するので 50 件ずつ
    chunk = 50
    for i in range(0, len(content_reqs), chunk):
        service.presentations().batchUpdate(
            presentationId=presentation_id,
            body={"requests": content_reqs[i : i + chunk]},
        ).execute()
        log.info("batch %d/%d done", i // chunk + 1, (len(content_reqs) + chunk - 1) // chunk)

    # スピーカーノートを反映
    _insert_speaker_notes(service, presentation_id, deck)
    return create_reqs + content_reqs


def _insert_speaker_notes(service, presentation_id: str, deck: Deck) -> None:
    pres = service.presentations().get(presentationId=presentation_id).execute()
    page_by_id = {p["objectId"]: p for p in pres.get("slides", [])}
    requests: list[dict] = []
    for slide in deck.slides:
        if not slide.speaker_notes:
            continue
        page = page_by_id.get(_id(slide.index, "page"))
        if not page:
            continue
        notes_props = page.get("slideProperties", {}).get("notesPage", {})
        notes_elem_id = (
            notes_props.get("notesProperties", {}).get("speakerNotesObjectId")
        )
        if not notes_elem_id:
            # 一部のレスポンスで階層が違うのでフォールバック
            for elem in notes_props.get("pageElements", []) or []:
                if "shape" in elem and elem["shape"].get("placeholder", {}).get(
                    "type"
                ) == "BODY":
                    notes_elem_id = elem["objectId"]
                    break
        if not notes_elem_id:
            log.warning("speaker notes id 取得失敗: slide %d", slide.index)
            continue
        requests.append(
            {"insertText": {"objectId": notes_elem_id, "text": slide.speaker_notes}}
        )
    if requests:
        for i in range(0, len(requests), 50):
            service.presentations().batchUpdate(
                presentationId=presentation_id,
                body={"requests": requests[i : i + 50]},
            ).execute()
        log.info("speaker notes inserted (%d slides)", len(requests))


def upload_images_and_get_urls(image_paths: dict[int, Path]) -> tuple[dict[int, str], list[str]]:
    """各画像を GCS public バケットにアップロード. (index→URL, 削除用 gs_uri 一覧)."""
    from .gcs import upload_image_public

    urls: dict[int, str] = {}
    gs_uris: list[str] = []
    for index, path in image_paths.items():
        gs_uri, url = upload_image_public(path)
        urls[index] = url
        gs_uris.append(gs_uri)
    return urls, gs_uris
