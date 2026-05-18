"""Drive アップローダ. Slides API は外部URLか Drive の画像しか貼れないため必要."""

from __future__ import annotations

import logging
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from .auth import get_credentials

log = logging.getLogger(__name__)


def _drive_service():
    return build("drive", "v3", credentials=get_credentials(), cache_discovery=False)


def upload_image_public(file_path: Path) -> tuple[str, str]:
    """PNG を Drive にアップロードし anyone-with-link 公開する.

    返り値: (file_id, public_url)
    """
    service = _drive_service()
    metadata = {"name": file_path.name, "mimeType": "image/png"}
    media = MediaFileUpload(str(file_path), mimetype="image/png")
    created = service.files().create(body=metadata, media_body=media, fields="id").execute()
    file_id = created["id"]
    service.permissions().create(
        fileId=file_id,
        body={"role": "reader", "type": "anyone"},
        fields="id",
    ).execute()
    url = f"https://drive.google.com/uc?export=download&id={file_id}"
    log.info("uploaded to Drive: %s -> %s", file_path.name, file_id)
    return file_id, url


def share_file(file_id: str, email: str, role: str = "writer") -> None:
    """指定ファイルを email に共有 (デフォルトは Editor)."""
    service = _drive_service()
    service.permissions().create(
        fileId=file_id,
        body={"role": role, "type": "user", "emailAddress": email},
        sendNotificationEmail=False,
        fields="id",
    ).execute()
    log.info("shared %s with %s as %s", file_id, email, role)


def delete_file(file_id: str) -> None:
    service = _drive_service()
    try:
        service.files().delete(fileId=file_id).execute()
        log.info("deleted Drive file: %s", file_id)
    except Exception as exc:  # noqa: BLE001
        log.warning("Drive file 削除失敗 (%s): %s", file_id, exc)
