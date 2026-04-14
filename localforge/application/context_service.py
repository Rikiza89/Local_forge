"""
コンテキスト管理サービス

プロジェクトのコンテキスト（context.md）の構築・更新・注入を担当するサービス。
ローリングサマリー戦略でコンテキストをトークン制限内に維持する。
"""

from __future__ import annotations

import logging
from pathlib import Path

from localforge.domain.exceptions import ContextUpdateError
from localforge.domain.models import GenerationPlan, PlanFile, Project
from localforge.domain.ports import FileSystemPort, GitPort, LLMPort

# ロガーの設定
logger = logging.getLogger(__name__)

# コンテキストの最大トークン数の目安（概算）
MAX_CONTEXT_TOKENS = 800

# コンテキスト更新時に読み込む最大行数
MAX_FILE_LINES_FOR_CONTEXT = 200

# コンテキスト更新用のシステムプロンプト
CONTEXT_UPDATE_SYSTEM_PROMPT = """あなたはプロジェクトのコンテキストドキュメントを管理するAIアシスタントです。
提供された情報をもとに、プロジェクトのコンテキストドキュメントを更新してください。

以下のルールに従ってください：
- ドキュメントは800トークン以内に収めてください
- 技術スタック、アーキテクチャの決定、ファイルの役割、主要なインターフェースを保持してください
- 些細な実装の詳細は省略してください
- Markdown形式で記述してください
- 日本語と英語を混在させて構いません"""

# プラン生成用のシステムプロンプトテンプレート
PLAN_GENERATION_SYSTEM_PROMPT = """あなたはエキスパートソフトウェアアーキテクトです。
ユーザーの要求を分析し、実装計画をJSON形式で返してください。

## 出力形式
必ず以下のJSON形式のみを返してください（マークダウンコードブロック不要）：

{{
  "project_name": "プロジェクト名",
  "description": "プロジェクトの説明",
  "tech_stack": ["技術1", "技術2"],
  "files": [
    {{
      "path": "相対/パス/to/file.ext",
      "description": "このファイルの役割",
      "dependencies": ["他/ファイル.ext"]
    }}
  ],
  "generation_order": ["相対/パス/to/file.ext"]
}}

## 注意事項
- generation_orderはfilesに含まれるパスのみを使用してください
- dependenciesは先に生成されるファイルのみを参照してください
- パスはプロジェクトルートからの相対パスを使用してください
- JSONのみを返し、説明や前置きは一切含めないでください"""


class ContextService:
    """
    コンテキスト管理サービスクラス。

    プロジェクトのコンテキスト（context.md）の構築・更新・注入を担当する。
    """

    def __init__(
        self,
        llm_port: LLMPort,
        filesystem_port: FileSystemPort,
        git_port: GitPort,
    ) -> None:
        """
        ContextServiceを初期化する。

        Args:
            llm_port: LLMバックエンドのポート
            filesystem_port: ファイルシステムのポート
            git_port: gitのポート
        """
        self._llm = llm_port
        self._fs = filesystem_port
        self._git = git_port
        logger.info("ContextServiceを初期化しました")

    def build_plan_prompt(
        self,
        project: Project,
        user_prompt: str,
    ) -> tuple[str, str]:
        """
        プラン生成用のシステムプロンプトとユーザープロンプトを構築する。

        Args:
            project: プロジェクトオブジェクト
            user_prompt: ユーザーの入力プロンプト

        Returns:
            (システムプロンプト, ユーザープロンプト) のタプル
        """
        # コンテキストドキュメントを読み込む
        context_content = self._read_context(project)

        # ファイルツリーのスナップショットを構築
        file_tree_text = self._build_file_tree_text(project.root_path)

        # 最近のgitログを取得
        git_log_text = self._get_recent_git_log(project.root_path)

        # ユーザープロンプトを構築
        full_user_prompt = f"""## プロジェクト情報
プロジェクト名: {project.root_path.name}
プロジェクトパス: {project.root_path}

## 現在のファイルツリー
{file_tree_text}

## プロジェクトコンテキスト
{context_content}

## 最近のgitコミット
{git_log_text}

## ユーザーリクエスト
{user_prompt}

上記の情報をもとに、実装計画をJSON形式で返してください。"""

        return PLAN_GENERATION_SYSTEM_PROMPT, full_user_prompt

    def build_generation_prompt(
        self,
        project: Project,
        plan: GenerationPlan,
        plan_file: PlanFile,
        generated_files: dict[str, str],
    ) -> tuple[str, str]:
        """
        ファイル生成用のシステムプロンプトとユーザープロンプトを構築する。

        Args:
            project: プロジェクトオブジェクト
            plan: 生成プラン
            plan_file: 生成対象のファイル情報
            generated_files: すでに生成されたファイルの辞書（パス→内容）

        Returns:
            (システムプロンプト, ユーザープロンプト) のタプル
        """
        # コンテキストドキュメントを読み込む
        context_content = self._read_context(project)

        # 依存ファイルの内容を収集
        dependency_contents = self._collect_dependencies(plan_file, generated_files)

        # ユーザープロンプトを構築
        system_prompt = """あなたはエキスパートソフトウェアエンジニアです。
指定されたファイルの完全なコードを生成してください。

## 重要な指示
- ファイルの内容のみを返してください
- マークダウンのコードフェンス（```）は使用しないでください
- 説明や前置き、後置きは一切含めないでください
- 生のファイル内容のみを返してください"""

        user_prompt = f"""## プロジェクトコンテキスト
{context_content}

## 生成プラン全体
{plan.to_json()}

## 依存ファイルの内容
{dependency_contents}

## 生成対象ファイル
パス: {plan_file.path}
説明: {plan_file.description}

上記の情報をもとに、{plan_file.path}の完全なファイル内容を生成してください。
マークダウンフェンスや説明文は一切含めず、生のファイル内容のみを返してください。"""

        return system_prompt, user_prompt

    def build_regeneration_prompt(
        self,
        project: Project,
        file_path: str,
        current_content: str,
        additional_instructions: str,
    ) -> tuple[str, str]:
        """
        ファイル再生成用のプロンプトを構築する。

        Args:
            project: プロジェクトオブジェクト
            file_path: 再生成するファイルのパス
            current_content: 現在のファイル内容
            additional_instructions: 追加の指示

        Returns:
            (システムプロンプト, ユーザープロンプト) のタプル
        """
        context_content = self._read_context(project)

        # git diffを取得
        full_path = project.root_path / file_path
        diff_content = self._git.get_diff(project.root_path, full_path)

        system_prompt = """あなたはエキスパートソフトウェアエンジニアです。
既存のファイルを指示に従って改善・更新してください。

## 重要な指示
- 更新されたファイルの内容のみを返してください
- マークダウンのコードフェンス（```）は使用しないでください
- 説明や前置き、後置きは一切含めないでください
- 生のファイル内容のみを返してください"""

        user_prompt = f"""## プロジェクトコンテキスト
{context_content}

## 現在のファイル内容
ファイルパス: {file_path}

{current_content}

## git diff（最新の変更）
{diff_content if diff_content else "（変更なし）"}

## 追加の指示
{additional_instructions}

上記の指示に従って、{file_path}の更新されたファイル内容を返してください。
マークダウンフェンスや説明文は一切含めず、生のファイル内容のみを返してください。"""

        return system_prompt, user_prompt

    def update_context(
        self,
        project: Project,
        model: str,
        file_path: str,
        file_description: str,
        generated_content: str,
    ) -> None:
        """
        ファイル生成後にcontext.mdをローリングサマリーで更新する。

        Args:
            project: プロジェクトオブジェクト
            model: 使用するOllamaモデル名
            file_path: 生成したファイルのパス
            file_description: ファイルの説明
            generated_content: 生成したファイルの内容

        Raises:
            ContextUpdateError: コンテキストの更新に失敗した場合
        """
        try:
            # 現在のコンテキストを読み込む
            current_context = self._read_context(project)

            # 生成したファイルの最初の200行を取得
            content_lines = generated_content.splitlines()[:MAX_FILE_LINES_FOR_CONTEXT]
            content_preview = "\n".join(content_lines)

            # コンテキスト更新プロンプトを構築
            update_prompt = f"""## 現在のプロジェクトコンテキスト
{current_context}

## 新しく生成されたファイル
パス: {file_path}
説明: {file_description}

コード（最初の{MAX_FILE_LINES_FOR_CONTEXT}行）:
{content_preview}

上記の情報をもとに、プロジェクトのコンテキストドキュメントを更新してください。
800トークン以内でMarkdown形式で記述してください。"""

            # LLMにコンテキスト更新を依頼
            logger.info(f"context.mdを更新中: {file_path}")
            updated_context = self._llm.complete(
                prompt=update_prompt,
                model=model,
                system_prompt=CONTEXT_UPDATE_SYSTEM_PROMPT,
                temperature=0.3,
            )

            # 更新されたコンテキストを書き込む
            self._fs.write_file(project.context_path, updated_context)
            logger.info(f"context.mdを更新しました ({len(updated_context)}文字)")

        except Exception as e:
            logger.error(f"context.mdの更新に失敗しました: {e}")
            raise ContextUpdateError(str(e)) from e

    def initialize_context(self, project: Project, plan: GenerationPlan) -> None:
        """
        生成プランをもとに初期のcontext.mdを作成する。

        Args:
            project: プロジェクトオブジェクト
            plan: 生成プラン
        """
        # 技術スタックのリスト
        tech_stack_text = "\n".join(f"- {tech}" for tech in plan.tech_stack)

        # ファイル一覧
        files_text = "\n".join(
            f"- `{f.path}`: {f.description}" for f in plan.files
        )

        initial_context = f"""# {plan.project_name}

## プロジェクト概要
{plan.description}

## 技術スタック
{tech_stack_text}

## 計画されたファイル構成
{files_text}

## 生成状況
まだファイルが生成されていません。
"""
        self._fs.write_file(project.context_path, initial_context)
        logger.info("初期context.mdを作成しました")

    def _read_context(self, project: Project) -> str:
        """
        context.mdの内容を読み込む（存在しない場合は空文字列を返す）。

        Args:
            project: プロジェクトオブジェクト

        Returns:
            context.mdの内容
        """
        if self._fs.exists(project.context_path):
            try:
                return self._fs.read_file(project.context_path)
            except Exception as e:
                logger.warning(f"context.mdの読み込みに失敗しました: {e}")
                return "（コンテキストの読み込みに失敗しました）"
        return "（コンテキストはまだ作成されていません）"

    def _build_file_tree_text(self, root_path: Path) -> str:
        """
        ファイルツリーをテキスト形式で構築する。

        Args:
            root_path: プロジェクトルートパス

        Returns:
            ファイルツリーのテキスト表現
        """
        try:
            lines = []
            self._build_tree_lines(root_path, root_path, lines, prefix="")
            if not lines:
                return "（ファイルなし）"
            # 最大50行に制限
            if len(lines) > 50:
                lines = lines[:50]
                lines.append("... (省略)")
            return "\n".join(lines)
        except Exception as e:
            logger.warning(f"ファイルツリーの構築に失敗しました: {e}")
            return "（ファイルツリーの取得に失敗しました）"

    def _build_tree_lines(
        self,
        path: Path,
        root: Path,
        lines: list[str],
        prefix: str,
        ignore_dirs: frozenset[str] | None = None,
    ) -> None:
        """
        ファイルツリーの行を再帰的に構築する（内部ヘルパー）。

        Args:
            path: 現在のパス
            root: ルートパス
            lines: 行を追加するリスト
            prefix: インデントプレフィックス
            ignore_dirs: 無視するディレクトリ名のセット
        """
        if ignore_dirs is None:
            ignore_dirs = frozenset([".git", ".localforge", "__pycache__", "node_modules", ".venv", "venv"])

        try:
            entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            return

        for i, entry in enumerate(entries):
            if entry.name in ignore_dirs or entry.name.startswith("."):
                continue

            is_last = i == len(entries) - 1
            connector = "└── " if is_last else "├── "
            lines.append(f"{prefix}{connector}{entry.name}")

            if entry.is_dir():
                extension = "    " if is_last else "│   "
                self._build_tree_lines(entry, root, lines, prefix + extension, ignore_dirs)

    def _collect_dependencies(
        self,
        plan_file: PlanFile,
        generated_files: dict[str, str],
    ) -> str:
        """
        依存ファイルの内容を収集してテキスト形式で返す。

        Args:
            plan_file: 生成対象のファイル情報
            generated_files: すでに生成されたファイルの辞書

        Returns:
            依存ファイルの内容テキスト
        """
        if not plan_file.dependencies:
            return "（依存ファイルなし）"

        sections = []
        for dep_path in plan_file.dependencies:
            if dep_path in generated_files:
                content = generated_files[dep_path]
                sections.append(f"### {dep_path}\n```\n{content}\n```")
            else:
                sections.append(f"### {dep_path}\n（まだ生成されていません）")

        return "\n\n".join(sections)

    def _get_recent_git_log(self, repo_path: Path) -> str:
        """
        最近のgitログをテキスト形式で取得する。

        Args:
            repo_path: リポジトリのルートパス

        Returns:
            gitログのテキスト
        """
        try:
            if not self._git.is_repo(repo_path):
                return "（gitリポジトリではありません）"
            return self._git.get_recent_log_text(repo_path, max_count=5)
        except Exception as e:
            logger.warning(f"gitログの取得に失敗しました: {e}")
            return "（gitログの取得に失敗しました）"
