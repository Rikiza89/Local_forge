"""
ドメインモデル定義

LocalForgeアプリケーションのコアドメインオブジェクトを定義するモジュール。
Pydanticを使用して型安全なデータモデルを提供する。
"""

from __future__ import annotations

import json
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator


class GenerationStatus(str, Enum):
    """ファイル生成の状態を表す列挙型"""

    PENDING = "pending"       # 生成待ち
    IN_PROGRESS = "in_progress"  # 生成中
    COMPLETED = "completed"   # 生成完了
    FAILED = "failed"         # 生成失敗
    SKIPPED = "skipped"       # スキップ


class Message(BaseModel):
    """LLMとのメッセージを表すモデル"""

    role: str = Field(..., description="メッセージの役割（user/assistant/system）")
    content: str = Field(..., description="メッセージの内容")
    timestamp: datetime = Field(default_factory=datetime.now, description="メッセージのタイムスタンプ")

    model_config = {"frozen": True}


class FileNode(BaseModel):
    """ファイルツリーの各ノードを表すモデル"""

    name: str = Field(..., description="ファイル/ディレクトリ名")
    path: Path = Field(..., description="プロジェクトルートからの相対パス")
    is_dir: bool = Field(default=False, description="ディレクトリかどうか")
    children: list[FileNode] = Field(default_factory=list, description="子ノードのリスト")
    size: int = Field(default=0, description="ファイルサイズ（バイト）")

    model_config = {"arbitrary_types_allowed": True}


class PlanFile(BaseModel):
    """生成プランの各ファイルエントリを表すモデル"""

    path: str = Field(..., description="生成するファイルの相対パス")
    description: str = Field(..., description="ファイルの役割・説明")
    dependencies: list[str] = Field(default_factory=list, description="依存するファイルパスのリスト")
    status: GenerationStatus = Field(default=GenerationStatus.PENDING, description="生成状態")
    generated_content: str | None = Field(default=None, description="生成されたファイル内容")


class GenerationPlan(BaseModel):
    """LLMが生成したプロジェクト計画を表すモデル"""

    project_name: str = Field(..., description="プロジェクト名")
    description: str = Field(..., description="プロジェクトの説明")
    tech_stack: list[str] = Field(default_factory=list, description="使用技術スタックのリスト")
    files: list[PlanFile] = Field(default_factory=list, description="生成するファイルのリスト")
    generation_order: list[str] = Field(default_factory=list, description="ファイル生成順序")

    @field_validator("generation_order")
    @classmethod
    def validate_generation_order(cls, v: list[str], info: Any) -> list[str]:
        """generation_orderのファイルパスがfilesに存在することを検証する"""
        if "files" in info.data:
            file_paths = {f.path for f in info.data["files"]}
            for path in v:
                if path not in file_paths:
                    raise ValueError(f"generation_orderに未定義のファイルパスが含まれています: {path}")
        return v

    def get_file_by_path(self, path: str) -> PlanFile | None:
        """指定したパスのPlanFileを取得する"""
        for f in self.files:
            if f.path == path:
                return f
        return None

    def to_json(self) -> str:
        """プランをJSON文字列に変換する"""
        return json.dumps(
            {
                "project_name": self.project_name,
                "description": self.description,
                "tech_stack": self.tech_stack,
                "files": [
                    {
                        "path": f.path,
                        "description": f.description,
                        "dependencies": f.dependencies,
                    }
                    for f in self.files
                ],
                "generation_order": self.generation_order,
            },
            ensure_ascii=False,
            indent=2,
        )


class ProjectConfig(BaseModel):
    """プロジェクト設定を表すモデル（.localforge/config.jsonに保存）"""

    project_name: str = Field(default="", description="プロジェクト名")
    selected_model: str = Field(default="", description="選択されたOllamaモデル名")
    context_strategy: str = Field(default="rolling_summary", description="コンテキスト管理戦略")
    created_at: datetime = Field(default_factory=datetime.now, description="プロジェクト作成日時")
    last_modified: datetime = Field(default_factory=datetime.now, description="最終更新日時")
    generation_count: int = Field(default=0, description="生成回数")

    model_config = {"arbitrary_types_allowed": True}

    def to_json(self) -> str:
        """設定をJSON文字列に変換する"""
        return self.model_dump_json(indent=2)


class Project(BaseModel):
    """プロジェクト全体を表すモデル"""

    root_path: Path = Field(..., description="プロジェクトのルートディレクトリパス")
    config: ProjectConfig = Field(default_factory=ProjectConfig, description="プロジェクト設定")
    current_plan: GenerationPlan | None = Field(default=None, description="現在の生成プラン")
    file_tree: FileNode | None = Field(default=None, description="ファイルツリーのルートノード")

    model_config = {"arbitrary_types_allowed": True}

    @property
    def localforge_dir(self) -> Path:
        """.localforgeディレクトリのパスを返す"""
        return self.root_path / ".localforge"

    @property
    def config_path(self) -> Path:
        """config.jsonのパスを返す"""
        return self.localforge_dir / "config.json"

    @property
    def context_path(self) -> Path:
        """context.mdのパスを返す"""
        return self.localforge_dir / "context.md"

    @property
    def generation_log_path(self) -> Path:
        """generation_log.jsonlのパスを返す"""
        return self.localforge_dir / "generation_log.jsonl"

    @property
    def app_log_path(self) -> Path:
        """app.logのパスを返す"""
        return self.localforge_dir / "app.log"


class GenerationLogEntry(BaseModel):
    """生成ログのエントリを表すモデル（generation_log.jsonlに追記）"""

    timestamp: datetime = Field(default_factory=datetime.now, description="ログエントリのタイムスタンプ")
    event_type: str = Field(..., description="イベントタイプ（generation/error/context_update等）")
    model: str = Field(default="", description="使用したOllamaモデル名")
    file_path: str = Field(default="", description="対象ファイルパス")
    prompt_tokens_estimate: int = Field(default=0, description="プロンプトトークン数の推定値")
    response_time_seconds: float = Field(default=0.0, description="レスポンス時間（秒）")
    success: bool = Field(default=True, description="成功したかどうか")
    error_message: str = Field(default="", description="エラーメッセージ（失敗時）")
    traceback: str = Field(default="", description="トレースバック（失敗時）")
    metadata: dict[str, Any] = Field(default_factory=dict, description="追加メタデータ")

    def to_jsonl(self) -> str:
        """JSONLフォーマットの文字列に変換する"""
        return self.model_dump_json() + "\n"


class GlobalPreferences(BaseModel):
    """グローバルユーザー設定を表すモデル（~/.localforge_prefs.jsonに保存）"""

    last_opened_folder: str = Field(default="", description="最後に開いたフォルダのパス")
    window_geometry: str = Field(default="1200x750", description="ウィンドウのジオメトリ文字列")
    window_x: int = Field(default=100, description="ウィンドウのX座標")
    window_y: int = Field(default=100, description="ウィンドウのY座標")
    theme: str = Field(default="default", description="UIテーマ名")

    def to_json(self) -> str:
        """設定をJSON文字列に変換する"""
        return self.model_dump_json(indent=2)
