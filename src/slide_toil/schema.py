"""Pydantic スキーマ。`slides.json` の構造を決定論的に縛る。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Layout = Literal["title", "content", "compare", "table", "thanks"]
Placement = Literal["right", "center", "bottom"]


class SlideImage(BaseModel):
    prompt: str = Field(..., min_length=10, description="挿絵生成プロンプト (人間が書く)")
    placement: Placement = "right"


class CompareBlock(BaseModel):
    left_title: str
    left: list[str] = Field(default_factory=list)
    right_title: str
    right: list[str] = Field(default_factory=list)


class Slide(BaseModel):
    index: int = Field(..., ge=1)
    layout: Layout
    title: str
    subtitle: str | None = None
    bullets: list[str] = Field(default_factory=list)
    table: list[list[str]] | None = None
    compare: CompareBlock | None = None
    speaker_notes: str = ""
    image: SlideImage | None = None
    duration_seconds: int = Field(30, ge=5, le=180)

    @model_validator(mode="after")
    def _check_layout(self) -> "Slide":
        if self.layout == "table" and not self.table:
            raise ValueError(f"slide {self.index}: layout=table だが table が空")
        if self.layout == "compare" and not self.compare:
            raise ValueError(f"slide {self.index}: layout=compare だが compare が空")
        if self.table is not None and len(self.table) < 2:
            raise ValueError(f"slide {self.index}: table は最低 2 行 (ヘッダ+1行) 必要")
        return self


class Deck(BaseModel):
    title: str
    subtitle: str
    presenter: str
    event: str | None = None
    date: str | None = None
    slides: list[Slide]

    @field_validator("slides")
    @classmethod
    def _check_indices(cls, v: list[Slide]) -> list[Slide]:
        for i, s in enumerate(v, start=1):
            if s.index != i:
                raise ValueError(f"slide index 不整合: position {i} に index={s.index}")
        return v

    @property
    def total_seconds(self) -> int:
        return sum(s.duration_seconds for s in self.slides)

    def assert_within_budget(self, max_seconds: int = 600, tolerance: int = 30) -> None:
        """合計時間が予算 ±tolerance に収まるか検証する."""
        total = self.total_seconds
        if total > max_seconds + tolerance:
            raise ValueError(
                f"想定時間オーバー: {total}s > {max_seconds}+{tolerance}s. "
                f"スライドを削るか duration_seconds を見直してください."
            )
        if total < max_seconds - tolerance * 4:
            raise ValueError(
                f"想定時間不足: {total}s < {max_seconds}-{tolerance * 4}s. "
                f"内容を足してください."
            )
