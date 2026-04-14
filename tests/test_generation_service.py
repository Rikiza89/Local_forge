"""
GenerationServiceのユニットテスト

LLMによるプラン生成・ファイル生成のロジックが
正しく動作することをモックを使用して検証するテスト。
"""

from __future__ import annotations

import json
import queue
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest

from localforge.application.context_service import ContextService
from localforge.application.generation_service import (
    EVENT_ALL_DONE,
    EVENT_ERROR,
    EVENT_PLAN_DONE,
    GenerationService,
)
from localforge.domain.exceptions import PlanParseError
from localforge.domain.models import GenerationPlan, PlanFile, Project, ProjectConfig


# ==================== フィクスチャ ====================

@pytest.fixture
def mock_llm() -> MagicMock:
    """モックLLMポートのフィクスチャ"""
    mock = MagicMock()
    mock.is_available.return_value = True
    return mock


@pytest.fixture
def mock_fs() -> MagicMock:
    """モックファイルシステムポートのフィクスチャ"""
    mock = MagicMock()
    mock.exists.return_value = False
    mock.read_file.return_value = ""
    return mock


@pytest.fixture
def mock_git() -> MagicMock:
    """モックgitポートのフィクスチャ"""
    mock = MagicMock()
    mock.is_repo.return_value = True
    mock.get_recent_log_text.return_value = "（コミット履歴なし）"
    mock.commit.return_value = "abc1234"
    return mock


@pytest.fixture
def mock_context_svc(mock_llm: MagicMock, mock_fs: MagicMock, mock_git: MagicMock) -> MagicMock:
    """モックContextServiceのフィクスチャ"""
    mock = MagicMock(spec=ContextService)
    mock.build_plan_prompt.return_value = ("system_prompt", "user_prompt")
    mock.build_generation_prompt.return_value = ("system_prompt", "user_prompt")
    mock.initialize_context.return_value = None
    mock.update_context.return_value = None
    return mock


@pytest.fixture
def generation_service(
    mock_llm: MagicMock,
    mock_fs: MagicMock,
    mock_git: MagicMock,
    mock_context_svc: MagicMock,
) -> GenerationService:
    """GenerationServiceのフィクスチャ"""
    return GenerationService(mock_llm, mock_fs, mock_git, mock_context_svc)


@pytest.fixture
def sample_project(tmp_path: Path) -> Project:
    """サンプルプロジェクトのフィクスチャ"""
    config = ProjectConfig(project_name="TestProject", selected_model="llama3.2")
    return Project(root_path=tmp_path, config=config)


@pytest.fixture
def sample_plan() -> GenerationPlan:
    """サンプル生成プランのフィクスチャ"""
    files = [
        PlanFile(path="main.py", description="エントリーポイント"),
        PlanFile(path="config.py", description="設定"),
    ]
    return GenerationPlan(
        project_name="TestApp",
        description="テスト用アプリ",
        tech_stack=["Python"],
        files=files,
        generation_order=["config.py", "main.py"],
    )


# ==================== _parse_plan_jsonのテスト ====================

class TestParsePlanJson:
    """_parse_plan_jsonメソッドのテスト"""

    def test_parse_valid_json(self, generation_service: GenerationService) -> None:
        """有効なJSONが正しくパースされることを確認する"""
        valid_json = json.dumps({
            "project_name": "MyApp",
            "description": "テスト用アプリ",
            "tech_stack": ["Python"],
            "files": [
                {"path": "main.py", "description": "エントリーポイント", "dependencies": []},
            ],
            "generation_order": ["main.py"],
        })

        plan = generation_service._parse_plan_json(valid_json)
        assert plan.project_name == "MyApp"
        assert len(plan.files) == 1
        assert plan.files[0].path == "main.py"

    def test_parse_json_with_markdown_fence(self, generation_service: GenerationService) -> None:
        """マークダウンコードブロック付きのJSONが正しくパースされることを確認する"""
        json_data = {
            "project_name": "MyApp",
            "description": "テスト",
            "tech_stack": [],
            "files": [{"path": "app.py", "description": "アプリ", "dependencies": []}],
            "generation_order": ["app.py"],
        }
        content_with_fence = f"```json\n{json.dumps(json_data)}\n```"

        plan = generation_service._parse_plan_json(content_with_fence)
        assert plan.project_name == "MyApp"

    def test_parse_json_with_surrounding_text(self, generation_service: GenerationService) -> None:
        """周囲にテキストがあるJSONが正しくパースされることを確認する"""
        json_data = {
            "project_name": "MyApp",
            "description": "テスト",
            "tech_stack": [],
            "files": [{"path": "app.py", "description": "アプリ", "dependencies": []}],
            "generation_order": ["app.py"],
        }
        content_with_text = f"Here is the plan:\n\n{json.dumps(json_data)}\n\nThis concludes the plan."

        plan = generation_service._parse_plan_json(content_with_text)
        assert plan.project_name == "MyApp"

    def test_parse_invalid_json_raises_error(self, generation_service: GenerationService) -> None:
        """無効なJSONがPlanParseErrorを発生させることを確認する"""
        with pytest.raises(PlanParseError):
            generation_service._parse_plan_json("This is not JSON at all")

    def test_parse_missing_json_raises_error(self, generation_service: GenerationService) -> None:
        """JSONが含まれていない場合にPlanParseErrorが発生することを確認する"""
        with pytest.raises(PlanParseError):
            generation_service._parse_plan_json("No JSON here")


# ==================== plan生成のテスト ====================

class TestGeneratePlanAsync:
    """generate_plan_asyncメソッドのテスト"""

    def test_plan_generation_success(
        self,
        generation_service: GenerationService,
        mock_llm: MagicMock,
        sample_project: Project,
    ) -> None:
        """プラン生成が成功することを確認する"""
        # モックのLLMストリームを設定
        plan_json = json.dumps({
            "project_name": "TestApp",
            "description": "テスト",
            "tech_stack": ["Python"],
            "files": [{"path": "main.py", "description": "メイン", "dependencies": []}],
            "generation_order": ["main.py"],
        })

        def mock_stream(*args, **kwargs):
            yield plan_json

        mock_llm.stream_completion = mock_stream

        ui_queue = queue.Queue()

        thread = generation_service.generate_plan_async(
            project=sample_project,
            model="llama3.2",
            user_prompt="Pythonアプリを作って",
            ui_queue=ui_queue,
        )
        thread.join(timeout=10)

        # キューのイベントを確認
        events = []
        while not ui_queue.empty():
            events.append(ui_queue.get_nowait())

        event_types = [e.event_type for e in events]
        assert EVENT_PLAN_DONE in event_types

    def test_plan_generation_with_invalid_json(
        self,
        generation_service: GenerationService,
        mock_llm: MagicMock,
        sample_project: Project,
    ) -> None:
        """無効なJSONがキューにエラーイベントを送ることを確認する"""
        def mock_stream(*args, **kwargs):
            yield "Invalid response, not JSON"

        mock_llm.stream_completion = mock_stream

        ui_queue = queue.Queue()

        thread = generation_service.generate_plan_async(
            project=sample_project,
            model="llama3.2",
            user_prompt="テスト",
            ui_queue=ui_queue,
        )
        thread.join(timeout=10)

        events = []
        while not ui_queue.empty():
            events.append(ui_queue.get_nowait())

        event_types = [e.event_type for e in events]
        assert EVENT_ERROR in event_types


# ==================== ファイル生成のテスト ====================

class TestGenerateFilesAsync:
    """generate_files_asyncメソッドのテスト"""

    def test_file_generation_success(
        self,
        generation_service: GenerationService,
        mock_llm: MagicMock,
        mock_fs: MagicMock,
        sample_project: Project,
        sample_plan: GenerationPlan,
    ) -> None:
        """ファイル生成が成功することを確認する"""
        # モックのLLMストリームを設定
        def mock_stream(*args, **kwargs):
            yield "# Generated Python file\n"
            yield "print('Hello, World!')\n"

        mock_llm.stream_completion = mock_stream

        ui_queue = queue.Queue()

        thread = generation_service.generate_files_async(
            project=sample_project,
            model="llama3.2",
            plan=sample_plan,
            ui_queue=ui_queue,
        )
        thread.join(timeout=15)

        events = []
        while not ui_queue.empty():
            events.append(ui_queue.get_nowait())

        event_types = [e.event_type for e in events]
        assert EVENT_ALL_DONE in event_types

        # ファイルが書き込まれたことを確認
        assert mock_fs.write_file.called

    def test_cancellation(
        self,
        generation_service: GenerationService,
        mock_llm: MagicMock,
        sample_project: Project,
        sample_plan: GenerationPlan,
    ) -> None:
        """生成がキャンセルできることを確認する"""
        import time

        def slow_stream(*args, **kwargs):
            for i in range(100):
                time.sleep(0.01)
                yield f"chunk_{i}"

        mock_llm.stream_completion = slow_stream

        ui_queue = queue.Queue()

        thread = generation_service.generate_files_async(
            project=sample_project,
            model="llama3.2",
            plan=sample_plan,
            ui_queue=ui_queue,
        )

        # 短い時間後にキャンセル
        import time
        time.sleep(0.05)
        generation_service.cancel()
        thread.join(timeout=5)

        # キャンセル後にスレッドが終了することを確認
        assert not thread.is_alive()
