"""
FileSystemAdapterのユニットテスト

ファイル読み書き・ディレクトリ操作が正しく動作することを検証するテスト。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from localforge.domain.exceptions import FileWriteError
from localforge.infrastructure.filesystem_adapter import FileSystemAdapter


@pytest.fixture
def adapter() -> FileSystemAdapter:
    """FileSystemAdapterのフィクスチャ"""
    return FileSystemAdapter()


class TestReadFile:
    """read_fileメソッドのテスト"""

    def test_read_existing_file(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """既存ファイルが正しく読み込まれることを確認する"""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Hello, World!", encoding="utf-8")

        content = adapter.read_file(test_file)
        assert content == "Hello, World!"

    def test_read_nonexistent_file(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """存在しないファイルを読み込もうとするとFileWriteErrorが発生することを確認する"""
        nonexistent = tmp_path / "nonexistent.txt"
        with pytest.raises(FileWriteError):
            adapter.read_file(nonexistent)

    def test_read_utf8_content(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """UTF-8コンテンツが正しく読み込まれることを確認する"""
        test_file = tmp_path / "japanese.txt"
        japanese_text = "こんにちは、世界！"
        test_file.write_text(japanese_text, encoding="utf-8")

        content = adapter.read_file(test_file)
        assert content == japanese_text


class TestWriteFile:
    """write_fileメソッドのテスト"""

    def test_write_new_file(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """新規ファイルが正しく書き込まれることを確認する"""
        test_file = tmp_path / "new_file.txt"
        adapter.write_file(test_file, "Hello, LocalForge!")
        assert test_file.read_text(encoding="utf-8") == "Hello, LocalForge!"

    def test_write_creates_parent_directories(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """親ディレクトリが存在しない場合に自動作成されることを確認する"""
        test_file = tmp_path / "deep" / "nested" / "dir" / "file.py"
        adapter.write_file(test_file, "print('hello')")
        assert test_file.exists()
        assert test_file.read_text(encoding="utf-8") == "print('hello')"

    def test_write_overwrites_existing_file(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """既存ファイルが上書きされることを確認する"""
        test_file = tmp_path / "overwrite.txt"
        test_file.write_text("original", encoding="utf-8")
        adapter.write_file(test_file, "overwritten")
        assert test_file.read_text(encoding="utf-8") == "overwritten"

    def test_write_utf8_content(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """UTF-8コンテンツが正しく書き込まれることを確認する"""
        test_file = tmp_path / "utf8.txt"
        japanese_text = "日本語のテキスト"
        adapter.write_file(test_file, japanese_text)
        assert test_file.read_text(encoding="utf-8") == japanese_text


class TestAppendFile:
    """append_fileメソッドのテスト"""

    def test_append_to_existing_file(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """既存ファイルへの追記が正しく動作することを確認する"""
        test_file = tmp_path / "append.txt"
        test_file.write_text("line1\n", encoding="utf-8")
        adapter.append_file(test_file, "line2\n")
        assert test_file.read_text(encoding="utf-8") == "line1\nline2\n"

    def test_append_creates_new_file(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """ファイルが存在しない場合に新規作成されることを確認する"""
        test_file = tmp_path / "new_append.txt"
        adapter.append_file(test_file, "first content")
        assert test_file.read_text(encoding="utf-8") == "first content"


class TestExists:
    """existsメソッドのテスト"""

    def test_exists_for_existing_file(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """既存ファイルに対してTrueが返されることを確認する"""
        test_file = tmp_path / "exists.txt"
        test_file.write_text("", encoding="utf-8")
        assert adapter.exists(test_file) is True

    def test_exists_for_nonexistent_file(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """存在しないファイルに対してFalseが返されることを確認する"""
        nonexistent = tmp_path / "nonexistent.txt"
        assert adapter.exists(nonexistent) is False

    def test_exists_for_directory(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """ディレクトリに対してTrueが返されることを確認する"""
        assert adapter.exists(tmp_path) is True


class TestEnsureDirectory:
    """ensure_directoryメソッドのテスト"""

    def test_creates_new_directory(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """新規ディレクトリが作成されることを確認する"""
        new_dir = tmp_path / "new_directory"
        adapter.ensure_directory(new_dir)
        assert new_dir.is_dir()

    def test_creates_nested_directories(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """ネストしたディレクトリが作成されることを確認する"""
        nested_dir = tmp_path / "a" / "b" / "c"
        adapter.ensure_directory(nested_dir)
        assert nested_dir.is_dir()

    def test_existing_directory_no_error(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """既存ディレクトリに対してエラーが発生しないことを確認する"""
        adapter.ensure_directory(tmp_path)  # エラーが発生しないことを確認


class TestBuildFileTree:
    """build_file_treeメソッドのテスト"""

    def test_build_simple_tree(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """シンプルなディレクトリツリーが正しく構築されることを確認する"""
        # テスト用ディレクトリ構造を作成
        (tmp_path / "file1.py").write_text("", encoding="utf-8")
        (tmp_path / "file2.txt").write_text("", encoding="utf-8")
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        (subdir / "nested.py").write_text("", encoding="utf-8")

        tree = adapter.build_file_tree(tmp_path)
        assert tree.name == tmp_path.name
        assert tree.is_dir is True
        assert len(tree.children) > 0

    def test_ignores_git_directory(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """gitディレクトリが無視されることを確認する"""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        (git_dir / "HEAD").write_text("", encoding="utf-8")
        (tmp_path / "main.py").write_text("", encoding="utf-8")

        tree = adapter.build_file_tree(tmp_path)
        # .gitが子ノードに含まれていないことを確認
        child_names = [child.name for child in tree.children]
        assert ".git" not in child_names

    def test_ignores_pycache(self, adapter: FileSystemAdapter, tmp_path: Path) -> None:
        """__pycache__が無視されることを確認する"""
        pycache = tmp_path / "__pycache__"
        pycache.mkdir()
        (pycache / "main.cpython-310.pyc").write_text("", encoding="utf-8")

        tree = adapter.build_file_tree(tmp_path)
        child_names = [child.name for child in tree.children]
        assert "__pycache__" not in child_names
