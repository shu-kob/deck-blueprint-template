"""ADC 認証と Google サービスクライアントの初期化."""

from __future__ import annotations

import os
from functools import lru_cache

import google.auth
from googleapiclient.discovery import Resource, build

SCOPES = [
    "https://www.googleapis.com/auth/cloud-platform",
    "https://www.googleapis.com/auth/presentations",
    "https://www.googleapis.com/auth/drive.file",
]


@lru_cache(maxsize=1)
def get_credentials():
    """認証情報を返す.

    優先順位:
    1. `GOOGLE_APPLICATION_CREDENTIALS` (サービスアカウント JSON) ※推奨
       - Workspace ポリシーで gcloud ADC + Slides/Drive スコープが弾かれる場合の正攻法
    2. `gcloud auth application-default login` の ADC
    """
    creds, _ = google.auth.default(scopes=SCOPES)
    return creds


def get_slides_service() -> Resource:
    return build("slides", "v1", credentials=get_credentials(), cache_discovery=False)


def get_project_id() -> str:
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        _, project = google.auth.default()
    if not project:
        raise RuntimeError(
            "GOOGLE_CLOUD_PROJECT が未設定で、ADC からもプロジェクトを解決できません."
        )
    return project


def get_location() -> str:
    return os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
