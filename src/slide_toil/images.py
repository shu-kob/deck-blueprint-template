"""挿絵生成 (確率論ゾーン).

人間が書いた prompt を Gemini で「Imagen 向けに整形」してから、
Imagen on Vertex AI で画像を生成する.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from .auth import get_location, get_project_id
from .schema import Deck, Slide

log = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3-flash-preview"
DEFAULT_IMAGEN_MODEL = "imagen-4.0-generate-001"

PROMPT_REFINE_INSTRUCTION = """あなたは画像生成モデル Imagen 用のプロンプトエンジニアです.
以下の日本語の指示を、Imagen が高品質な挿絵を生成しやすい英語プロンプトに書き換えてください.

ルール:
- スタイル: minimalist, flat illustration, tech presentation style, soft pastel background
- アスペクト比は 4:3
- 文字 (text/letters) は描かない
- 出力は英語プロンプトのみ. 説明文や前置きは禁止
"""


def _build_client(location: str | None = None):
    """google-genai クライアントを Vertex AI モードで作る."""
    from google import genai

    return genai.Client(
        vertexai=True,
        project=get_project_id(),
        location=location or get_location(),
    )


def refine_prompt(client, prompt_ja: str, model: str = DEFAULT_GEMINI_MODEL) -> str:
    """日本語プロンプトを英語に整形 (確率論)."""
    response = client.models.generate_content(
        model=model,
        contents=f"{PROMPT_REFINE_INSTRUCTION}\n\n--- 入力 ---\n{prompt_ja}",
    )
    text = (response.text or "").strip()
    if not text:
        log.warning("Gemini が空文字を返した. 元プロンプトを使う.")
        return prompt_ja
    return text


def generate_image(client, prompt_en: str, model: str = DEFAULT_IMAGEN_MODEL) -> bytes:
    """Imagen で画像生成. 返り値は PNG バイト列."""
    response = client.models.generate_images(
        model=model,
        prompt=prompt_en,
        config={
            "number_of_images": 1,
            "aspect_ratio": "4:3",
            "safety_filter_level": "block_only_high",
        },
    )
    if not response.generated_images:
        raise RuntimeError("Imagen が画像を返しませんでした")
    return response.generated_images[0].image.image_bytes


def image_path_for(out_dir: Path, slide: Slide) -> Path:
    return out_dir / f"slide_{slide.index:02d}.png"


def generate_images_for_deck(
    deck: Deck,
    out_dir: Path,
    *,
    skip_existing: bool = True,
    gemini_model: str | None = None,
    imagen_model: str | None = None,
) -> dict[int, Path]:
    """各スライドの挿絵を生成. `slide.index -> 保存先 Path` を返す."""
    out_dir.mkdir(parents=True, exist_ok=True)
    gemini_model = gemini_model or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    imagen_model = imagen_model or os.environ.get("IMAGEN_MODEL", DEFAULT_IMAGEN_MODEL)

    # Gemini 3 系は global ロケーションでのみ提供. Imagen は region 必須.
    gemini_location = os.environ.get("GEMINI_LOCATION", "global")
    imagen_location = os.environ.get("IMAGEN_LOCATION", "us-central1")
    gemini_client = _build_client(location=gemini_location)
    imagen_client = _build_client(location=imagen_location)
    generated: dict[int, Path] = {}

    for slide in deck.slides:
        if slide.image is None:
            continue
        target = image_path_for(out_dir, slide)
        if skip_existing and target.exists():
            log.info("skip (cached): %s", target)
            generated[slide.index] = target
            continue

        log.info("[slide %02d] refining prompt (gemini @ %s)...", slide.index, gemini_location)
        prompt_en = refine_prompt(gemini_client, slide.image.prompt, model=gemini_model)
        log.info("[slide %02d] generating image (imagen @ %s)...", slide.index, imagen_location)
        png_bytes = generate_image(imagen_client, prompt_en, model=imagen_model)
        target.write_bytes(png_bytes)
        log.info("[slide %02d] saved -> %s", slide.index, target)
        generated[slide.index] = target

    return generated
