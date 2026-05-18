"""CLI エントリポイント."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

import click
from dotenv import load_dotenv
from pydantic import ValidationError

from .schema import Deck

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
log = logging.getLogger("slide-toil")


def _load_deck(path: Path) -> Deck:
    raw = json.loads(path.read_text(encoding="utf-8"))
    try:
        return Deck.model_validate(raw)
    except ValidationError as e:
        click.echo(f"スキーマ違反:\n{e}", err=True)
        sys.exit(2)


@click.group()
def main() -> None:
    """deck-blueprint: 決定論×確率論でLTスライドを組み立てる."""
    load_dotenv()


@main.command()
@click.argument("slides_json", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--max-seconds",
    default=600,
    show_default=True,
    help="想定発表時間 (秒). 合計時間との差分を検証.",
)
def validate(slides_json: Path, max_seconds: int) -> None:
    """slides.json をスキーマ検証し、合計時間も確認."""
    deck = _load_deck(slides_json)
    deck.assert_within_budget(max_seconds=max_seconds)
    click.echo(f"OK: {len(deck.slides)} slides, total {deck.total_seconds}s")
    for s in deck.slides:
        click.echo(
            f"  [{s.index:02d}] {s.layout:<8} {s.duration_seconds:>3}s  {s.title}"
        )


@main.command("generate-images")
@click.argument("slides_json", type=click.Path(exists=True, path_type=Path))
@click.option("--out-dir", default="out/images", type=click.Path(path_type=Path))
@click.option(
    "--force",
    is_flag=True,
    default=False,
    help="既存ファイルがあっても再生成する.",
)
@click.option("--gemini-model", default=None, help="例: gemini-2.5-flash")
@click.option("--imagen-model", default=None, help="例: imagen-4.0-generate-001")
def generate_images_cmd(
    slides_json: Path,
    out_dir: Path,
    force: bool,
    gemini_model: str | None,
    imagen_model: str | None,
) -> None:
    """各スライドの挿絵を Vertex AI Gemini + Imagen で生成 (確率論ゾーン)."""
    from .images import generate_images_for_deck

    deck = _load_deck(slides_json)
    paths = generate_images_for_deck(
        deck,
        out_dir,
        skip_existing=not force,
        gemini_model=gemini_model,
        imagen_model=imagen_model,
    )
    click.echo(f"generated/cached {len(paths)} images at {out_dir}")


@main.command("build-slides")
@click.argument("slides_json", type=click.Path(exists=True, path_type=Path))
@click.option(
    "--presentation-id",
    envvar="PRESENTATION_ID",
    required=True,
    help="ターゲット Google Slides の ID (URL の /d/<ID>/edit).",
)
@click.option("--images-dir", default="out/images", type=click.Path(path_type=Path))
@click.option(
    "--no-images", is_flag=True, default=False, help="画像挿入をスキップ"
)
@click.option(
    "--dry-run",
    is_flag=True,
    default=False,
    help="Slides API を叩かず batchUpdate リクエストを stdout に出す.",
)
@click.option(
    "--keep-drive-files",
    is_flag=True,
    default=False,
    help="アップロードした Drive 上の画像を残す (デフォルトは削除).",
)
def build_slides_cmd(
    slides_json: Path,
    presentation_id: str,
    images_dir: Path,
    no_images: bool,
    dry_run: bool,
    keep_drive_files: bool,
) -> None:
    """slides.json と挿絵を Google Slides に書き込む (決定論ゾーン)."""
    from .images import image_path_for
    from .slides import build_presentation, upload_images_and_get_urls

    deck = _load_deck(slides_json)

    image_urls: dict[int, str] = {}
    drive_ids: list[str] = []
    if not no_images and not dry_run:
        image_paths: dict[int, Path] = {}
        for s in deck.slides:
            if s.image is None:
                continue
            p = image_path_for(images_dir, s)
            if p.exists():
                image_paths[s.index] = p
            else:
                click.echo(
                    f"warn: slide {s.index} に挿絵指定があるが {p} が無い. "
                    f"先に generate-images を実行してください.",
                    err=True,
                )
        if image_paths:
            click.echo(f"uploading {len(image_paths)} images to Drive...")
            image_urls, drive_ids = upload_images_and_get_urls(image_paths)

    try:
        requests = build_presentation(
            deck, presentation_id, images=image_urls, dry_run=dry_run
        )
        if dry_run:
            click.echo(json.dumps(requests, ensure_ascii=False, indent=2))
        else:
            click.echo(
                f"OK: built {len(deck.slides)} slides into "
                f"https://docs.google.com/presentation/d/{presentation_id}/edit"
            )
    finally:
        if drive_ids and not keep_drive_files:
            from .gcs import delete_blob

            for gs_uri in drive_ids:
                delete_blob(gs_uri)


@main.command()
@click.argument("slides_json", type=click.Path(exists=True, path_type=Path))
@click.option("--presentation-id", envvar="PRESENTATION_ID", required=True)
@click.option("--images-dir", default="out/images", type=click.Path(path_type=Path))
@click.option("--no-images", is_flag=True, default=False)
@click.pass_context
def run(
    ctx: click.Context,
    slides_json: Path,
    presentation_id: str,
    images_dir: Path,
    no_images: bool,
) -> None:
    """validate → generate-images → build-slides を順に実行."""
    ctx.invoke(validate, slides_json=slides_json, max_seconds=600)
    if not no_images:
        ctx.invoke(
            generate_images_cmd,
            slides_json=slides_json,
            out_dir=images_dir,
            force=False,
            gemini_model=None,
            imagen_model=None,
        )
    ctx.invoke(
        build_slides_cmd,
        slides_json=slides_json,
        presentation_id=presentation_id,
        images_dir=images_dir,
        no_images=no_images,
        dry_run=False,
        keep_drive_files=False,
    )


if __name__ == "__main__":
    main()
