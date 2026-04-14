"""
ファイルシステムアダプター

ファイルの読み書き・ディレクトリ操作を担当するインフラストラクチャアダプター。
pathlib.Pathを使用してすべてのパス操作を行う。
"""

from __future__ import annotations

import fnmatch
import logging
from pathlib import Path

from localforge.domain.exceptions import FileWriteError
from localforge.domain.models import FileNode

# ロガーの設定
logger = logging.getLogger(__name__)

# デフォルトの無視パターン
DEFAULT_IGNORE_PATTERNS = [
    ".git",
    ".localforge",
    "__pycache__",
    "*.pyc",
    "*.pyo",
    ".DS_Store",
    "node_modules",
    ".venv",
    "venv",
    "*.egg-info",
    ".pytest_cache",
    ".mypy_cache",
    "*.swp",
    "*.swo",
    ".idea",
    ".vscode",
]


class FileSystemAdapter:
    """
    ファイルシステム操作の実装クラス。

    pathlib.Pathを使用してすべてのファイル操作を提供する。
    FileSystemPortプロトコルを実装する。
    """

    def __init__(self, encoding: str = "utf-8") -> None:
        """
        FileSystemAdapterを初期化する。

        Args:
            encoding: ファイルの文字エンコーディング
        """
        self._encoding = encoding
        logger.info(f"FileSystemAdapterを初期化しました: エンコーディング={encoding}")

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
        try:
            content = path.read_text(encoding=self._encoding)
            logger.debug(f"ファイルを読み込みました: {path} ({len(content)}文字)")
            return content
        except FileNotFoundError as e:
            raise FileWriteError(str(path), f"ファイルが見つかりません: {e}") from e
        except PermissionError as e:
            raise FileWriteError(str(path), f"アクセス権限がありません: {e}") from e
        except OSError as e:
            raise FileWriteError(str(path), str(e)) from e

    def write_file(self, path: Path, content: str) -> None:
        """
        ファイルに内容を書き込む（親ディレクトリを自動作成）。

        Args:
            path: 書き込むファイルのパス
            content: 書き込む内容

        Raises:
            FileWriteError: ファイルの書き込みに失敗した場合
        """
        try:
            # 親ディレクトリが存在しない場合は作成
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding=self._encoding)
            logger.debug(f"ファイルを書き込みました: {path} ({len(content)}文字)")
        except PermissionError as e:
            raise FileWriteError(str(path), f"アクセス権限がありません: {e}") from e
        except OSError as e:
            raise FileWriteError(str(path), str(e)) from e

    def append_file(self, path: Path, content: str) -> None:
        """
        ファイルに内容を追記する。

        Args:
            path: 追記するファイルのパス
            content: 追記する内容

        Raises:
            FileWriteError: ファイルへの追記に失敗した場合
        """
        try:
            # 親ディレクトリが存在しない場合は作成
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding=self._encoding) as f:
                f.write(content)
            logger.debug(f"ファイルに追記しました: {path} ({len(content)}文字)")
        except PermissionError as e:
            raise FileWriteError(str(path), f"アクセス権限がありません: {e}") from e
        except OSError as e:
            raise FileWriteError(str(path), str(e)) from e

    def exists(self, path: Path) -> bool:
        """
        パスが存在するかどうかを確認する。

        Args:
            path: 確認するパス

        Returns:
            存在する場合はTrue、そうでない場合はFalse
        """
        return path.exists()

    def ensure_directory(self, path: Path) -> None:
        """
        ディレクトリが存在することを確認し、なければ作成する。

        Args:
            path: 確認/作成するディレクトリのパス
        """
        path.mkdir(parents=True, exist_ok=True)
        logger.debug(f"ディレクトリを確認/作成しました: {path}")

    def build_file_tree(
        self,
        root: Path,
        ignore_patterns: list[str] | None = None,
    ) -> FileNode:
        """
        指定したルートからファイルツリーを構築する。

        Args:
            root: ツリーのルートディレクトリ
            ignore_patterns: 無視するパターンのリスト

        Returns:
            ファイルツリーのルートノード
        """
        # デフォルトの無視パターンを使用
        patterns = ignore_patterns if ignore_patterns is not None else DEFAULT_IGNORE_PATTERNS

        def _should_ignore(name: str) -> bool:
            """ファイル/ディレクトリ名が無視パターンに一致するか確認する"""
            return any(fnmatch.fnmatch(name, pattern) for pattern in patterns)

        def _build_node(path: Path, relative_to: Path) -> FileNode:
            """再帰的にファイルノードを構築する"""
            is_dir = path.is_dir()
            rel_path = path.relative_to(relative_to)

            node = FileNode(
                name=path.name,
                path=rel_path,
                is_dir=is_dir,
                size=path.stat().st_size if not is_dir else 0,
            )

            # ディレクトリの場合は子ノードを再帰的に構築
            if is_dir:
                children = []
                try:
                    # ディレクトリとファイルを分けてソート
                    entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
                    for entry in entries:
                        if not _should_ignore(entry.name):
                            children.append(_build_node(entry, relative_to))
                except PermissionError:
                    logger.warning(f"ディレクトリへのアクセス権限がありません: {path}")
                node.children = children

            return node

        logger.debug(f"ファイルツリーを構築中: {root}")
        return _build_node(root, root.parent)

    def list_files(self, directory: Path) -> list[Path]:
        """
        ディレクトリ内のすべてのファイルを再帰的に列挙する。

        Args:
            directory: 一覧を取得するディレクトリ

        Returns:
            ファイルパスのリスト
        """
        try:
            files = [p for p in directory.rglob("*") if p.is_file()]
            logger.debug(f"ファイル一覧を取得しました: {directory} ({len(files)}件)")
            return sorted(files)
        except PermissionError as e:
            logger.warning(f"ディレクトリへのアクセス権限がありません: {directory}: {e}")
            return []

    def read_file_lines(self, path: Path, max_lines: int | None = None) -> list[str]:
        """
        ファイルを行単位で読み込む。

        Args:
            path: 読み込むファイルのパス
            max_lines: 読み込む最大行数（Noneの場合はすべて読み込む）

        Returns:
            行のリスト

        Raises:
            FileWriteError: ファイルの読み込みに失敗した場合
        """
        content = self.read_file(path)
        lines = content.splitlines()

        if max_lines is not None:
            lines = lines[:max_lines]

        return lines

    def get_file_size(self, path: Path) -> int:
        """
        ファイルサイズをバイト単位で取得する。

        Args:
            path: サイズを取得するファイルのパス

        Returns:
            ファイルサイズ（バイト）
        """
        try:
            return path.stat().st_size
        except OSError:
            return 0
