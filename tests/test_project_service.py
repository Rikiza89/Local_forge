"""
ProjectServiceのユニットテスト

プロジェクト管理サービスが正しく動作することを
モックを使用して検証するテスト。
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, call

import pytest

from localforge.application.project_service import ProjectService
from localforge.domain.exceptions import GitOperationError
from localforge.domain.models import Project, ProjectConfig


@pytest.fixture
def mock_fs() -> MagicMock:
    """モックFileSystemAdapterのフィクスチャ"""
    mock = MagicMock()
    mock.exists.return_value = False
    mock.read_file.return_value = "{}"
    return mock


@pytest.fixture
def mock_git() -> MagicMock:
    """モックGitAdapterのフィクスチャ"""
    mock = MagicMock()
    mock.is_repo.return_value = False
    mock.get_status.return_value = "On branch main\nnothing to commit"
    mock.get_current_branch.return_value = "main"
    mock.commit.return_value = "abc1234"
    return mock


@pytest.fixture
def project_service(mock_fs: MagicMock, mock_git: MagicMock) -> ProjectService:
    """ProjectServiceのフィクスチャ"""
    return ProjectService(mock_fs, mock_git)


class TestLoadOrCreateProject:
    """load_or_create_projectメソッドのテスト"""

    def test_creates_new_project(
        self,
        project_service: ProjectService,
        mock_fs: MagicMock,
        tmp_path: Path,
    ) -> None:
        """新規プロジェクトが正しく作成されることを確認する"""
        mock_fs.exists.return_value = False

        project = project_service.load_or_create_project(tmp_path)

        assert project.root_path == tmp_path
        assert mock_fs.ensure_directory.called

    def test_loads_existing_project(
        self,
        project_service: ProjectService,
        mock_fs: MagicMock,
        tmp_path: Path,
    ) -> None:
        """既存プロジェクトが正しくロードされることを確認する"""
        # config.jsonが存在する場合をシミュレート
        config_data = ProjectConfig(
            project_name="ExistingProject",
            selected_model="codellama",
        )

        def mock_exists(path: Path) -> bool:
            return "config.json" in str(path)

        mock_fs.exists.side_effect = mock_exists
        mock_fs.read_file.return_value = config_data.to_json()

        project = project_service.load_or_create_project(tmp_path)

        assert project.root_path == tmp_path
        assert project.config.project_name == "ExistingProject"
        assert project.config.selected_model == "codellama"

    def test_initializes_git_repository(
        self,
        project_service: ProjectService,
        mock_git: MagicMock,
        tmp_path: Path,
    ) -> None:
        """gitリポジトリが初期化されることを確認する"""
        mock_git.is_repo.return_value = False

        project_service.load_or_create_project(tmp_path)

        mock_git.init.assert_called_once()

    def test_skips_git_init_if_already_repo(
        self,
        project_service: ProjectService,
        mock_git: MagicMock,
        tmp_path: Path,
    ) -> None:
        """すでにgitリポジトリの場合はinitをスキップすることを確認する"""
        mock_git.is_repo.return_value = True

        project_service.load_or_create_project(tmp_path)

        mock_git.init.assert_not_called()


class TestSaveConfig:
    """save_configメソッドのテスト"""

    def test_saves_config_to_file(
        self,
        project_service: ProjectService,
        mock_fs: MagicMock,
        tmp_path: Path,
    ) -> None:
        """設定がファイルに保存されることを確認する"""
        project = Project(root_path=tmp_path, config=ProjectConfig(project_name="Test"))
        project_service.save_config(project)

        mock_fs.write_file.assert_called()
        # 書き込まれたパスを確認
        written_path = mock_fs.write_file.call_args[0][0]
        assert "config.json" in str(written_path)


class TestUpdateModel:
    """update_modelメソッドのテスト"""

    def test_updates_selected_model(
        self,
        project_service: ProjectService,
        mock_fs: MagicMock,
        tmp_path: Path,
    ) -> None:
        """選択されたモデルが更新されることを確認する"""
        project = Project(root_path=tmp_path)
        project_service.update_model(project, "llama3.2")
        assert project.config.selected_model == "llama3.2"


class TestGetGitStatus:
    """get_git_statusメソッドのテスト"""

    def test_returns_status_when_git_repo(
        self,
        project_service: ProjectService,
        mock_git: MagicMock,
        tmp_path: Path,
    ) -> None:
        """gitリポジトリの場合にステータスが返されることを確認する"""
        mock_git.is_repo.return_value = True
        mock_git.get_status.return_value = "On branch main"

        project = Project(root_path=tmp_path)
        status = project_service.get_git_status(project)
        assert status == "On branch main"

    def test_returns_message_when_not_git_repo(
        self,
        project_service: ProjectService,
        mock_git: MagicMock,
        tmp_path: Path,
    ) -> None:
        """gitリポジトリでない場合にメッセージが返されることを確認する"""
        mock_git.is_repo.return_value = False

        project = Project(root_path=tmp_path)
        status = project_service.get_git_status(project)
        assert "gitリポジトリではありません" in status


class TestGitCommitAll:
    """git_commit_allメソッドのテスト"""

    def test_commits_all_changes(
        self,
        project_service: ProjectService,
        mock_git: MagicMock,
        tmp_path: Path,
    ) -> None:
        """すべての変更がコミットされることを確認する"""
        mock_git.is_repo.return_value = True
        mock_git.commit.return_value = "def5678"

        project = Project(root_path=tmp_path)
        commit_hash = project_service.git_commit_all(project)

        mock_git.add_all.assert_called_once()
        mock_git.commit.assert_called_once()
        assert commit_hash == "def5678"

    def test_raises_error_when_not_git_repo(
        self,
        project_service: ProjectService,
        mock_git: MagicMock,
        tmp_path: Path,
    ) -> None:
        """gitリポジトリでない場合にGitOperationErrorが発生することを確認する"""
        mock_git.is_repo.return_value = False

        project = Project(root_path=tmp_path)
        with pytest.raises(GitOperationError):
            project_service.git_commit_all(project)
