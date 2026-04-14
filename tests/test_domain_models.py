"""
ドメインモデルのユニットテスト

GenerationPlan、PlanFile、ProjectConfig等のモデルが
正しく動作することを検証するテスト。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from localforge.domain.models import (
    GenerationPlan,
    GenerationStatus,
    GlobalPreferences,
    Message,
    PlanFile,
    Project,
    ProjectConfig,
)


class TestPlanFile:
    """PlanFileモデルのテスト"""

    def test_create_plan_file(self) -> None:
        """PlanFileが正しく作成されることを確認する"""
        plan_file = PlanFile(
            path="src/main.py",
            description="エントリーポイント",
            dependencies=[],
        )
        assert plan_file.path == "src/main.py"
        assert plan_file.description == "エントリーポイント"
        assert plan_file.dependencies == []
        assert plan_file.status == GenerationStatus.PENDING
        assert plan_file.generated_content is None

    def test_plan_file_with_dependencies(self) -> None:
        """依存関係が正しく設定されることを確認する"""
        plan_file = PlanFile(
            path="src/app.py",
            description="アプリケーション本体",
            dependencies=["src/config.py", "src/models.py"],
        )
        assert len(plan_file.dependencies) == 2
        assert "src/config.py" in plan_file.dependencies

    def test_plan_file_status_update(self) -> None:
        """ステータスが正しく更新されることを確認する"""
        plan_file = PlanFile(path="test.py", description="テスト")
        assert plan_file.status == GenerationStatus.PENDING
        plan_file.status = GenerationStatus.COMPLETED
        assert plan_file.status == GenerationStatus.COMPLETED


class TestGenerationPlan:
    """GenerationPlanモデルのテスト"""

    def _make_sample_plan(self) -> GenerationPlan:
        """テスト用サンプルプランを作成する"""
        files = [
            PlanFile(path="main.py", description="エントリーポイント"),
            PlanFile(path="config.py", description="設定"),
            PlanFile(path="app.py", description="アプリ", dependencies=["config.py"]),
        ]
        return GenerationPlan(
            project_name="TestApp",
            description="テスト用アプリ",
            tech_stack=["Python", "FastAPI"],
            files=files,
            generation_order=["config.py", "main.py", "app.py"],
        )

    def test_create_generation_plan(self) -> None:
        """GenerationPlanが正しく作成されることを確認する"""
        plan = self._make_sample_plan()
        assert plan.project_name == "TestApp"
        assert len(plan.files) == 3
        assert len(plan.generation_order) == 3

    def test_get_file_by_path(self) -> None:
        """get_file_by_pathが正しく動作することを確認する"""
        plan = self._make_sample_plan()
        found = plan.get_file_by_path("main.py")
        assert found is not None
        assert found.path == "main.py"
        assert found.description == "エントリーポイント"

    def test_get_file_by_path_not_found(self) -> None:
        """存在しないパスでget_file_by_pathがNoneを返すことを確認する"""
        plan = self._make_sample_plan()
        found = plan.get_file_by_path("nonexistent.py")
        assert found is None

    def test_to_json(self) -> None:
        """to_jsonが有効なJSONを返すことを確認する"""
        plan = self._make_sample_plan()
        json_str = plan.to_json()

        # JSONとしてパース可能か確認
        data = json.loads(json_str)
        assert data["project_name"] == "TestApp"
        assert len(data["files"]) == 3
        assert "generation_order" in data

    def test_invalid_generation_order(self) -> None:
        """generation_orderに未定義のパスが含まれるとバリデーションエラーになることを確認する"""
        files = [PlanFile(path="main.py", description="エントリーポイント")]
        with pytest.raises(ValueError):
            GenerationPlan(
                project_name="Test",
                description="Test",
                files=files,
                generation_order=["main.py", "nonexistent.py"],
            )


class TestProjectConfig:
    """ProjectConfigモデルのテスト"""

    def test_default_config(self) -> None:
        """デフォルト設定が正しく作成されることを確認する"""
        config = ProjectConfig()
        assert config.project_name == ""
        assert config.selected_model == ""
        assert config.context_strategy == "rolling_summary"
        assert config.generation_count == 0

    def test_to_json(self) -> None:
        """to_jsonが有効なJSONを返すことを確認する"""
        config = ProjectConfig(project_name="MyProject", selected_model="llama3.2")
        json_str = config.to_json()
        data = json.loads(json_str)
        assert data["project_name"] == "MyProject"
        assert data["selected_model"] == "llama3.2"


class TestProject:
    """Projectモデルのテスト"""

    def test_project_paths(self, tmp_path: Path) -> None:
        """プロジェクトのパスプロパティが正しいことを確認する"""
        project = Project(root_path=tmp_path)
        assert project.localforge_dir == tmp_path / ".localforge"
        assert project.config_path == tmp_path / ".localforge" / "config.json"
        assert project.context_path == tmp_path / ".localforge" / "context.md"
        assert project.generation_log_path == tmp_path / ".localforge" / "generation_log.jsonl"

    def test_project_with_config(self, tmp_path: Path) -> None:
        """プロジェクトが設定と共に作成されることを確認する"""
        config = ProjectConfig(project_name="TestProject")
        project = Project(root_path=tmp_path, config=config)
        assert project.config.project_name == "TestProject"


class TestGlobalPreferences:
    """GlobalPreferencesモデルのテスト"""

    def test_default_preferences(self) -> None:
        """デフォルト設定が正しく作成されることを確認する"""
        prefs = GlobalPreferences()
        assert prefs.last_opened_folder == ""
        assert prefs.window_geometry == "1200x750"
        assert prefs.theme == "default"

    def test_to_json(self) -> None:
        """to_jsonが有効なJSONを返すことを確認する"""
        prefs = GlobalPreferences(last_opened_folder="/home/user/projects")
        json_str = prefs.to_json()
        data = json.loads(json_str)
        assert data["last_opened_folder"] == "/home/user/projects"


class TestMessage:
    """Messageモデルのテスト"""

    def test_create_message(self) -> None:
        """Messageが正しく作成されることを確認する"""
        msg = Message(role="user", content="Hello, World!")
        assert msg.role == "user"
        assert msg.content == "Hello, World!"
        assert msg.timestamp is not None

    def test_message_immutability(self) -> None:
        """Messageがイミュータブルであることを確認する"""
        msg = Message(role="user", content="Test")
        with pytest.raises(Exception):
            msg.role = "assistant"
