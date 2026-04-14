"""
統合テスト

プラン生成 → ファイル生成 → コミットのパイプライン全体を
モックOllamaとファイルシステムを使用して検証するテスト。
"""

from __future__ import annotations

import json
import queue
import time
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock

import pytest

from localforge.application.context_service import ContextService
from localforge.application.generation_service import (
    EVENT_ALL_DONE,
    EVENT_ERROR,
    EVENT_PLAN_DONE,
    GenerationService,
)
from localforge.application.project_service import ProjectService
from localforge.domain.models import GenerationPlan, Project, ProjectConfig
from localforge.infrastructure.filesystem_adapter import FileSystemAdapter
from localforge.infrastructure.git_adapter import GitAdapter


# ==================== モックファクトリ ====================

def make_mock_llm(plan_json: str | None = None, file_content: str = "# Generated\npass\n") -> MagicMock:
    """
    モックLLMを作成する。

    Args:
        plan_json: プラン生成時に返すJSON（Noneの場合はデフォルトを使用）
        file_content: ファイル生成時に返すコンテンツ

    Returns:
        モックLLMオブジェクト
    """
    mock = MagicMock()
    mock.is_available.return_value = True

    if plan_json is None:
        plan_json = json.dumps({
            "project_name": "IntegrationTestApp",
            "description": "統合テスト用アプリ",
            "tech_stack": ["Python"],
            "files": [
                {
                    "path": "main.py",
                    "description": "エントリーポイント",
                    "dependencies": [],
                },
                {
                    "path": "config.py",
                    "description": "設定モジュール",
                    "dependencies": [],
                },
            ],
            "generation_order": ["config.py", "main.py"],
        })

    call_count = [0]

    def mock_stream(prompt: str, model: str, system_prompt: str = "", temperature: float = 0.7):
        call_count[0] += 1
        if call_count[0] == 1:
            # 最初の呼び出しはプラン生成
            yield plan_json
        else:
            # 以降はファイル生成
            yield file_content

    mock.stream_completion.side_effect = mock_stream

    def mock_complete(prompt: str, model: str, system_prompt: str = "", temperature: float = 0.7) -> str:
        return "Updated context document"

    mock.complete.side_effect = mock_complete

    return mock


def make_mock_git() -> MagicMock:
    """モックGitAdapterを作成する"""
    mock = MagicMock(spec=GitAdapter)
    mock.is_repo.return_value = True
    mock.get_status.return_value = "On branch main"
    mock.get_current_branch.return_value = "main"
    mock.get_recent_log_text.return_value = "（コミット履歴なし）"
    mock.commit.return_value = "abc1234"
    mock.get_diff.return_value = ""
    mock.get_log.return_value = []
    return mock


# ==================== 統合テスト ====================

class TestPlanToGeneratePipeline:
    """プラン生成 → ファイル生成パイプラインの統合テスト"""

    def test_full_pipeline(self, tmp_path: Path) -> None:
        """プラン生成からファイル生成までの全パイプラインが動作することを確認する"""
        # 実際のFileSystemAdapterを使用（tmpディレクトリ上）
        fs = FileSystemAdapter()
        mock_git = make_mock_git()
        mock_llm = make_mock_llm()

        # サービスを構築
        context_svc = ContextService(mock_llm, fs, mock_git)
        generation_svc = GenerationService(mock_llm, fs, mock_git, context_svc)

        # プロジェクトのセットアップ
        localforge_dir = tmp_path / ".localforge"
        localforge_dir.mkdir()
        (localforge_dir / "context.md").write_text("# Test Project\n", encoding="utf-8")
        (localforge_dir / "generation_log.jsonl").write_text("", encoding="utf-8")

        project = Project(
            root_path=tmp_path,
            config=ProjectConfig(project_name="IntegrationTestApp"),
        )

        ui_queue = queue.Queue()

        # プラン生成
        plan_thread = generation_svc.generate_plan_async(
            project=project,
            model="llama3.2",
            user_prompt="簡単なPythonアプリを作ってください",
            ui_queue=ui_queue,
        )
        plan_thread.join(timeout=30)

        # プラン生成のイベントを確認
        events = []
        while not ui_queue.empty():
            events.append(ui_queue.get_nowait())

        event_types = [e.event_type for e in events]
        assert EVENT_PLAN_DONE in event_types, f"EVENT_PLAN_DONEが含まれていません: {event_types}"

        # プランを取得
        plan_event = next(e for e in events if e.event_type == EVENT_PLAN_DONE)
        plan: GenerationPlan = plan_event.data
        assert plan.project_name == "IntegrationTestApp"
        assert len(plan.files) == 2

        # ファイル生成（別のキューを使用）
        gen_queue = queue.Queue()
        gen_thread = generation_svc.generate_files_async(
            project=project,
            model="llama3.2",
            plan=plan,
            ui_queue=gen_queue,
        )
        gen_thread.join(timeout=60)

        # ファイル生成のイベントを確認
        gen_events = []
        while not gen_queue.empty():
            gen_events.append(gen_queue.get_nowait())

        gen_event_types = [e.event_type for e in gen_events]
        assert EVENT_ALL_DONE in gen_event_types, f"EVENT_ALL_DONEが含まれていません: {gen_event_types}"

        # ファイルが実際に書き込まれたことを確認
        config_py = tmp_path / "config.py"
        main_py = tmp_path / "main.py"
        assert config_py.exists(), "config.pyが生成されていません"
        assert main_py.exists(), "main.pyが生成されていません"

    def test_pipeline_with_invalid_plan_json(self, tmp_path: Path) -> None:
        """無効なプランJSONに対してエラーが適切に処理されることを確認する"""
        fs = FileSystemAdapter()
        mock_git = make_mock_git()
        mock_llm = make_mock_llm(plan_json="This is not valid JSON")

        context_svc = ContextService(mock_llm, fs, mock_git)
        generation_svc = GenerationService(mock_llm, fs, mock_git, context_svc)

        # .localforgeディレクトリをセットアップ
        localforge_dir = tmp_path / ".localforge"
        localforge_dir.mkdir()
        (localforge_dir / "context.md").write_text("", encoding="utf-8")
        (localforge_dir / "generation_log.jsonl").write_text("", encoding="utf-8")

        project = Project(
            root_path=tmp_path,
            config=ProjectConfig(project_name="ErrorTest"),
        )

        ui_queue = queue.Queue()

        thread = generation_svc.generate_plan_async(
            project=project,
            model="llama3.2",
            user_prompt="テスト",
            ui_queue=ui_queue,
        )
        thread.join(timeout=15)

        events = []
        while not ui_queue.empty():
            events.append(ui_queue.get_nowait())

        event_types = [e.event_type for e in events]
        assert EVENT_ERROR in event_types, f"EVENT_ERRORが含まれていません: {event_types}"


class TestProjectServiceIntegration:
    """ProjectServiceの統合テスト（実際のファイルシステムを使用）"""

    def test_load_and_save_project(self, tmp_path: Path) -> None:
        """プロジェクトのロードと保存が正しく動作することを確認する"""
        fs = FileSystemAdapter()
        mock_git = make_mock_git()
        project_service = ProjectService(fs, mock_git)

        # 新規プロジェクトを作成
        project = project_service.load_or_create_project(tmp_path)
        assert project.root_path == tmp_path
        assert (tmp_path / ".localforge").is_dir()
        assert (tmp_path / ".localforge" / "config.json").exists()
        assert (tmp_path / ".localforge" / "context.md").exists()

        # モデルを更新
        project_service.update_model(project, "codellama")
        assert project.config.selected_model == "codellama"

        # プロジェクトを再ロードして設定が保持されているか確認
        reloaded = project_service.load_or_create_project(tmp_path)
        assert reloaded.config.selected_model == "codellama"

    def test_gitignore_setup(self, tmp_path: Path) -> None:
        """.gitignoreが正しく設定されることを確認する"""
        fs = FileSystemAdapter()
        mock_git = make_mock_git()
        project_service = ProjectService(fs, mock_git)

        project_service.load_or_create_project(tmp_path)

        gitignore_path = tmp_path / ".gitignore"
        if gitignore_path.exists():
            content = gitignore_path.read_text(encoding="utf-8")
            assert "LocalForge" in content
