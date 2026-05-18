"""Cloud Storage アップローダ.

SA の Drive 容量がゼロのため Drive 経由は使えず、GCS 公開バケット経由で
Slides API の `createImage` に渡す URL を提供する.
"""

from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path

from google.cloud import storage

from .auth import get_credentials, get_project_id

log = logging.getLogger(__name__)


def _client() -> storage.Client:
    return storage.Client(project=get_project_id(), credentials=get_credentials())


def default_bucket_name() -> str:
    return os.environ.get("GCS_BUCKET") or f"slide-toil-{get_project_id()}"


def upload_image_public(file_path: Path, bucket_name: str | None = None) -> tuple[str, str]:
    """PNG を public GCS バケットにアップロードし URL を返す.

    返り値: (gs_uri, public_url)
    """
    bucket_name = bucket_name or default_bucket_name()
    blob_name = f"images/{uuid.uuid4().hex}_{file_path.name}"
    bucket = _client().bucket(bucket_name)
    blob = bucket.blob(blob_name)
    blob.upload_from_filename(str(file_path), content_type="image/png")
    public_url = f"https://storage.googleapis.com/{bucket_name}/{blob_name}"
    log.info("uploaded to GCS: %s", public_url)
    return f"gs://{bucket_name}/{blob_name}", public_url


def delete_blob(gs_uri: str) -> None:
    """gs://bucket/object 形式の URI からオブジェクトを削除."""
    if not gs_uri.startswith("gs://"):
        return
    _, _, rest = gs_uri.partition("gs://")
    bucket_name, _, blob_name = rest.partition("/")
    try:
        _client().bucket(bucket_name).blob(blob_name).delete()
        log.info("deleted GCS object: %s", gs_uri)
    except Exception as exc:  # noqa: BLE001
        log.warning("GCS delete failed (%s): %s", gs_uri, exc)
