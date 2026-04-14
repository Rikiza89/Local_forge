"""
プロジェクト管理サービス

プロジェクトのライフサイクル（作成・ロード・設定管理）を担当するサービス。
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from localforge.domain.exceptions import GitOperationError, LocalForgeError
from localforge.domain.models import Project, ProjectConfig
from localforge.domain.ports import FileSystemPort, GitPort

# ロガーの設定
logger = logging.getLogger(__name__)

# デフォルトのgitユーザー設定
DEFAULT_GIT_USER_NAME = "LocalForge"
DEFAULT_GIT_USER_EMAIL = "localforge@local"

# .gitignoreに追加するエントリ
GITIGNORE_ENTRIES = [
    "# LocalForge自動生成ファイル",
    ".localforge/app.log",
    ".localforge/config.json",
    "",
    "# 追跡するLocalForgeファイル（除外から除く）",
    "!.localforge/context.md",
    "!.localforge/generation_log.jsonl",
]


class ProjectService:
    """
    プロジェクト管理サービスクラス。

    プロジェクトの作成・ロード・設定の保存・gitの初期化を担当する。
    """

    def __init__(
        self,
        filesystem_port: FileSystemPort,
        git_port: GitPort,
    ) -> None:
        """
        ProjectServiceを初期化する。

        Args:
            filesystem_port: ファイルシステムのポート
            git_port: gitのポート
        """
        self._fs = filesystem_port
        self._git = git_port
        logger.info("ProjectServiceを初期化しました")

    def load_or_create_project(self, root_path: Path) -> Project:
        """
        プロジェクトをロードまたは新規作成する。

        既存の.localforge/config.jsonがあればロード、なければ新規作成する。

        Args:
            root_path: プロジェクトのルートディレクトリパス

        Returns:
            プロジェクトオブジェクト

        Raises:
            LocalForgeError: プロジェクトの作成に失敗した場合
        """
        logger.info(f"プロジェクトをロード/作成中: {root_path}")

        # .localforgeディレクトリを作成
        localforge_dir = root_path / ".localforge"
        self._fs.ensure_directory(localforge_dir)

        # プロジェクト設定のロードまたは作成
        config_path = localforge_dir / "config.json"
        if self._fs.exists(config_path):
            config = self._load_config(config_path)
            logger.info(f"既存プロジェクトをロードしました: {config.project_name}")
        else:
            config = ProjectConfig(project_name=root_path.name)
            logger.info(f"新規プロジェクトを作成しました: {config.project_name}")

        project = Project(root_path=root_path, config=config)

        # 初期ファイルを設定
        self._initialize_project_files(project)

        # .gitignoreを設定
        self._setup_gitignore(root_path)

        # gitリポジトリを初期化（まだの場合）
        self._initialize_git(project)

        return project

    def save_config(self, project: Project) -> None:
        """
        プロジェクト設定をconfig.jsonに保存する。

        Args:
            project: 保存するプロジェクトオブジェクト
        """
        try:
            from datetime import datetime
            project.config.last_modified = datetime.now()
            self._fs.write_file(project.config_path, project.config.to_json())
            logger.debug(f"プロジェクト設定を保存しました: {project.config_path}")
        except Exception as e:
            logger.error(f"プロジェクト設定の保存に失敗しました: {e}")
            raise LocalForgeError(f"設定の保存に失敗しました: {e}") from e

    def update_model(self, project: Project, model_name: str) -> None:
        """
        選択されたモデルを設定に保存する。

        Args:
            project: プロジェクトオブジェクト
            model_name: 選択されたモデル名
        """
        project.config.selected_model = model_name
        self.save_config(project)
        logger.info(f"モデルを更新しました: {model_name}")

    def get_git_status(self, project: Project) -> str:
        """
        gitのステータスを取得する。

        Args:
            project: プロジェクトオブジェクト

        Returns:
            git statusの出力文字列
        """
        if not self._git.is_repo(project.root_path):
            return "（gitリポジトリではありません）"
        return self._git.get_status(project.root_path)

    def get_current_branch(self, project: Project) -> str:
        """
        現在のgitブランチ名を取得する。

        Args:
            project: プロジェクトオブジェクト

        Returns:
            ブランチ名
        """
        if not self._git.is_repo(project.root_path):
            return "（未初期化）"
        return self._git.get_current_branch(project.root_path)

    def git_init(self, project: Project) -> None:
        """
        gitリポジトリを手動で初期化する。

        Args:
            project: プロジェクトオブジェクト

        Raises:
            GitOperationError: git initに失敗した場合
        """
        self._git.init(project.root_path)
        self._configure_git_user(project.root_path)
        logger.info(f"gitリポジトリを手動初期化しました: {project.root_path}")

    def git_commit_all(self, project: Project, message: str | None = None) -> str:
        """
        すべての変更をコミットする。

        Args:
            project: プロジェクトオブジェクト
            message: コミットメッセージ（Noneの場合はデフォルトメッセージ）

        Returns:
            コミットハッシュ

        Raises:
            GitOperationError: コミットに失敗した場合
        """
        if not self._git.is_repo(project.root_path):
            raise GitOperationError("git commit", "gitリポジトリが初期化されていません")

        commit_message = message or "chore: commit all changes via LocalForge"
        self._git.add_all(project.root_path)
        return self._git.commit(project.root_path, commit_message)

    def get_git_diff(self, project: Project) -> str:
        """
        git diffを取得する。

        Args:
            project: プロジェクトオブジェクト

        Returns:
            git diffの出力文字列
        """
        if not self._git.is_repo(project.root_path):
            return "（gitリポジトリではありません）"
        return self._git.get_diff(project.root_path)

    def get_git_log(self, project: Project, max_count: int = 20) -> list[dict[str, str]]:
        """
        コミット履歴を取得する。

        Args:
            project: プロジェクトオブジェクト
            max_count: 取得する最大コミット数

        Returns:
            コミット情報のリスト
        """
        if not self._git.is_repo(project.root_path):
            return []
        return self._git.get_log(project.root_path, max_count)

    def _load_config(self, config_path: Path) -> ProjectConfig:
        """
        config.jsonからプロジェクト設定をロードする。

        Args:
            config_path: config.jsonのパス

        Returns:
            ProjectConfigオブジェクト
        """
        try:
            content = self._fs.read_file(config_path)
            data = json.loads(content)
            return ProjectConfig(**data)
        except Exception as e:
            logger.warning(f"設定のロードに失敗しました。デフォルト設定を使用します: {e}")
            return ProjectConfig()

    def _initialize_project_files(self, project: Project) -> None:
        """
        プロジェクトの必要なファイルを初期化する。

        Args:
            project: プロジェクトオブジェクト
        """
        # context.mdが存在しない場合は作成
        if not self._fs.exists(project.context_path):
            self._fs.write_file(
                project.context_path,
                f"# {project.config.project_name}\n\n（まだコンテキストが作成されていません）\n",
            )

        # generation_log.jsonlが存在しない場合は作成（空ファイル）
        if not self._fs.exists(project.generation_log_path):
            self._fs.write_file(project.generation_log_path, "")

        # 設定を保存
        self.save_config(project)

    def _setup_gitignore(self, root_path: Path) -> None:
        """
        .gitignoreを設定する（LocalForge関連のエントリを追加）。

        Args:
            root_path: プロジェクトのルートパス
        """
        gitignore_path = root_path / ".gitignore"

        try:
            # 既存の.gitignoreを読み込む
            if self._fs.exists(gitignore_path):
                existing_content = self._fs.read_file(gitignore_path)
            else:
                existing_content = ""

            # LocalForge関連のエントリが既にあるか確認
            if "LocalForge" in existing_content:
                return

            # エントリを追加
            new_entries = "\n" + "\n".join(GITIGNORE_ENTRIES) + "\n"
            self._fs.append_file(gitignore_path, new_entries)
            logger.debug(".gitignoreにLocalForgeエントリを追加しました")

        except Exception as e:
            logger.warning(f".gitignoreの設定に失敗しました: {e}")

    def _initialize_git(self, project: Project) -> None:
        """
        gitリポジトリを初期化する（まだの場合）。

        Args:
            project: プロジェクトオブジェクト
        """
        if not self._git.is_repo(project.root_path):
            try:
                self._git.init(project.root_path)
                self._configure_git_user(project.root_path)
                logger.info(f"gitリポジトリを初期化しました: {project.root_path}")
            except GitOperationError as e:
                logger.warning(f"gitリポジトリの初期化に失敗しました: {e}")

    def _configure_git_user(self, repo_path: Path) -> None:
        """
        gitユーザー設定を行う（設定がない場合）。

        Args:
            repo_path: リポジトリのルートパス
        """
        try:
            # hasattrでconfigure_userメソッドの存在確認
            if hasattr(self._git, "configure_user"):
                self._git.configure_user(repo_path, DEFAULT_GIT_USER_NAME, DEFAULT_GIT_USER_EMAIL)
        except Exception as e:
            logger.warning(f"gitユーザー設定に失敗しました: {e}")
