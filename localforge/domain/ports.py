"""
ポートインターフェース定義

Clean Architectureにおけるポート（インターフェース）を定義するモジュール。
typing.Protocolを使用して依存性逆転の原則を実現する。
"""

from __future__ import annotations

from pathlib import Path
from typing import Generator, Protocol, runtime_checkable

from localforge.domain.models import FileNode, GenerationPlan, GenerationLogEntry


@runtime_checkable
class LLMPort(Protocol):
    """LLMバックエンドとのインターフェースを定義するプロトコル"""

    def list_models(self) -> list[str]:
        """
        利用可能なモデルの一覧を取得する。

        Returns:
            モデル名のリスト

        Raises:
            OllamaConnectionError: Ollamaサーバーに接続できない場合
        """
        ...

    def stream_completion(
        self,
        prompt: str,
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
    ) -> Generator[str, None, None]:
        """
        LLMからのレスポンスをストリーミングで取得する。

        Args:
            prompt: ユーザープロンプト
            model: 使用するモデル名
            system_prompt: システムプロンプト
            temperature: 生成温度（0.0〜1.0）

        Yields:
            生成されたテキストチャンク

        Raises:
            OllamaConnectionError: Ollamaサーバーに接続できない場合
            OllamaModelNotFoundError: 指定したモデルが存在しない場合
        """
        ...

    def complete(
        self,
        prompt: str,
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
    ) -> str:
        """
        LLMから完全なレスポンスを取得する（非ストリーミング）。

        Args:
            prompt: ユーザープロンプト
            model: 使用するモデル名
            system_prompt: システムプロンプト
            temperature: 生成温度（0.0〜1.0）

        Returns:
            生成されたテキスト全文

        Raises:
            OllamaConnectionError: Ollamaサーバーに接続できない場合
            OllamaModelNotFoundError: 指定したモデルが存在しない場合
        """
        ...

    def is_available(self) -> bool:
        """
        Ollamaサーバーが利用可能かどうかを確認する。

        Returns:
            利用可能な場合はTrue、そうでない場合はFalse
        """
        ...


@runtime_checkable
class FileSystemPort(Protocol):
    """ファイルシステム操作のインターフェースを定義するプロトコル"""

    def read_file(self, path: Path) -> str:
        """
        ファイルの内容を読み込む。

        Args:
            path: 読み込むファイルのパス

        Returns:
            ファイルの内容文字列

        Raises:
            FileWriteError: ファイルの読み込みに失敗した場合
        """
        ...

    def write_file(self, path: Path, content: str) -> None:
        """
        ファイルに内容を書き込む（親ディレクトリを自動作成）。

        Args:
            path: 書き込むファイルのパス
            content: 書き込む内容

        Raises:
            FileWriteError: ファイルの書き込みに失敗した場合
        """
        ...

    def append_file(self, path: Path, content: str) -> None:
        """
        ファイルに内容を追記する。

        Args:
            path: 追記するファイルのパス
            content: 追記する内容

        Raises:
            FileWriteError: ファイルへの追記に失敗した場合
        """
        ...

    def exists(self, path: Path) -> bool:
        """
        パスが存在するかどうかを確認する。

        Args:
            path: 確認するパス

        Returns:
            存在する場合はTrue、そうでない場合はFalse
        """
        ...

    def ensure_directory(self, path: Path) -> None:
        """
        ディレクトリが存在することを確認し、なければ作成する。

        Args:
            path: 確認/作成するディレクトリのパス
        """
        ...

    def build_file_tree(self, root: Path, ignore_patterns: list[str]) -> FileNode:
        """
        指定したルートからファイルツリーを構築する。

        Args:
            root: ツリーのルートディレクトリ
            ignore_patterns: 無視するパターンのリスト

        Returns:
            ファイルツリーのルートノード
        """
        ...

    def list_files(self, directory: Path) -> list[Path]:
        """
        ディレクトリ内のファイル一覧を取得する。

        Args:
            directory: 一覧を取得するディレクトリ

        Returns:
            ファイルパスのリスト
        """
        ...


@runtime_checkable
class GitPort(Protocol):
    """git操作のインターフェースを定義するプロトコル"""

    def init(self, path: Path) -> None:
        """
        指定したパスでgitリポジトリを初期化する。

        Args:
            path: 初期化するリポジトリのパス

        Raises:
            GitOperationError: git initに失敗した場合
        """
        ...

    def is_repo(self, path: Path) -> bool:
        """
        指定したパスがgitリポジトリかどうかを確認する。

        Args:
            path: 確認するパス

        Returns:
            gitリポジトリの場合はTrue、そうでない場合はFalse
        """
        ...

    def add(self, repo_path: Path, file_path: Path) -> None:
        """
        ファイルをステージングエリアに追加する。

        Args:
            repo_path: リポジトリのルートパス
            file_path: ステージングするファイルのパス

        Raises:
            GitOperationError: git addに失敗した場合
        """
        ...

    def add_all(self, repo_path: Path) -> None:
        """
        すべての変更をステージングエリアに追加する。

        Args:
            repo_path: リポジトリのルートパス

        Raises:
            GitOperationError: git add -Aに失敗した場合
        """
        ...

    def commit(self, repo_path: Path, message: str) -> str:
        """
        ステージングされた変更をコミットする。

        Args:
            repo_path: リポジトリのルートパス
            message: コミットメッセージ

        Returns:
            コミットハッシュ

        Raises:
            GitOperationError: git commitに失敗した場合
        """
        ...

    def get_status(self, repo_path: Path) -> str:
        """
        リポジトリの現在の状態を取得する。

        Args:
            repo_path: リポジトリのルートパス

        Returns:
            git statusの出力文字列
        """
        ...

    def get_diff(self, repo_path: Path, file_path: Path | None = None) -> str:
        """
        差分を取得する。

        Args:
            repo_path: リポジトリのルートパス
            file_path: 特定ファイルの差分を取得する場合はそのパス

        Returns:
            git diffの出力文字列
        """
        ...

    def get_log(self, repo_path: Path, max_count: int = 20) -> list[dict[str, str]]:
        """
        コミット履歴を取得する。

        Args:
            repo_path: リポジトリのルートパス
            max_count: 取得する最大コミット数

        Returns:
            コミット情報のリスト（hash, message, author, date）
        """
        ...

    def get_current_branch(self, repo_path: Path) -> str:
        """
        現在のブランチ名を取得する。

        Args:
            repo_path: リポジトリのルートパス

        Returns:
            ブランチ名
        """
        ...


@runtime_checkable
class LogPort(Protocol):
    """ログ記録のインターフェースを定義するプロトコル"""

    def log_entry(self, entry: GenerationLogEntry) -> None:
        """
        ログエントリを記録する。

        Args:
            entry: 記録するログエントリ
        """
        ...
