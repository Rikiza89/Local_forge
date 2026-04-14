"""
gitアダプター

git操作を担当するインフラストラクチャアダプター。
GitPythonを優先的に使用し、失敗した場合はsubprocessフォールバックを使用する。
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from localforge.domain.exceptions import GitOperationError

# ロガーの設定
logger = logging.getLogger(__name__)

# GitPythonのインポートを試みる（オプショナル）
try:
    import git
    HAS_GITPYTHON = True
    logger.info("GitPythonを使用します")
except ImportError:
    HAS_GITPYTHON = False
    logger.warning("GitPythonが利用できません。subprocessフォールバックを使用します")


class GitAdapter:
    """
    git操作の実装クラス。

    GitPythonを優先的に使用し、利用できない場合はsubprocessを使用する。
    GitPortプロトコルを実装する。
    """

    def __init__(self) -> None:
        """GitAdapterを初期化する。"""
        logger.info(f"GitAdapterを初期化しました (GitPython: {HAS_GITPYTHON})")

    def init(self, path: Path) -> None:
        """
        指定したパスでgitリポジトリを初期化する。

        Args:
            path: 初期化するリポジトリのパス

        Raises:
            GitOperationError: git initに失敗した場合
        """
        try:
            if HAS_GITPYTHON:
                git.Repo.init(str(path))
            else:
                self._run_git(path, ["init"])
            logger.info(f"gitリポジトリを初期化しました: {path}")
        except Exception as e:
            raise GitOperationError("git init", str(e)) from e

    def is_repo(self, path: Path) -> bool:
        """
        指定したパスがgitリポジトリかどうかを確認する。

        Args:
            path: 確認するパス

        Returns:
            gitリポジトリの場合はTrue、そうでない場合はFalse
        """
        try:
            if HAS_GITPYTHON:
                git.Repo(str(path), search_parent_directories=True)
                return True
            else:
                result = self._run_git(path, ["rev-parse", "--git-dir"], check=False)
                return result.returncode == 0
        except Exception:
            return False

    def add(self, repo_path: Path, file_path: Path) -> None:
        """
        ファイルをステージングエリアに追加する。

        Args:
            repo_path: リポジトリのルートパス
            file_path: ステージングするファイルのパス（絶対パスまたは相対パス）

        Raises:
            GitOperationError: git addに失敗した場合
        """
        try:
            # ファイルパスをリポジトリルートからの相対パスに変換
            if file_path.is_absolute():
                rel_path = str(file_path.relative_to(repo_path))
            else:
                rel_path = str(file_path)

            if HAS_GITPYTHON:
                repo = git.Repo(str(repo_path), search_parent_directories=True)
                repo.index.add([rel_path])
            else:
                self._run_git(repo_path, ["add", rel_path])

            logger.debug(f"git addを実行しました: {rel_path}")
        except GitOperationError:
            raise
        except Exception as e:
            raise GitOperationError("git add", str(e)) from e

    def add_all(self, repo_path: Path) -> None:
        """
        すべての変更をステージングエリアに追加する。

        Args:
            repo_path: リポジトリのルートパス

        Raises:
            GitOperationError: git add -Aに失敗した場合
        """
        try:
            if HAS_GITPYTHON:
                repo = git.Repo(str(repo_path), search_parent_directories=True)
                repo.git.add(A=True)
            else:
                self._run_git(repo_path, ["add", "-A"])
            logger.debug(f"git add -Aを実行しました: {repo_path}")
        except GitOperationError:
            raise
        except Exception as e:
            raise GitOperationError("git add -A", str(e)) from e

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
        try:
            if HAS_GITPYTHON:
                repo = git.Repo(str(repo_path), search_parent_directories=True)
                # index.diff("HEAD") は初回コミット前（HEADなし）に例外を投げるため使わない
                # repo.index.commit() は初回コミットでも正常動作する
                commit_obj = repo.index.commit(message)
                commit_hash = commit_obj.hexsha[:8]
            else:
                result = self._run_git(repo_path, ["commit", "-m", message])
                # コミットハッシュを抽出（git commitの出力から）
                commit_hash = "unknown"
                for line in result.stdout.splitlines():
                    if "] " in line:
                        parts = line.split("]")[0].split("[")
                        if len(parts) > 1:
                            commit_hash = parts[-1].split()[-1]
                            break

            logger.info(f"コミットしました: {commit_hash} - {message}")
            return commit_hash
        except GitOperationError:
            raise
        except Exception as e:
            raise GitOperationError("git commit", str(e)) from e

    def get_status(self, repo_path: Path) -> str:
        """
        リポジトリの現在の状態を取得する。

        Args:
            repo_path: リポジトリのルートパス

        Returns:
            git statusの出力文字列
        """
        try:
            if HAS_GITPYTHON:
                repo = git.Repo(str(repo_path), search_parent_directories=True)
                return repo.git.status()
            else:
                result = self._run_git(repo_path, ["status"])
                return result.stdout
        except Exception as e:
            logger.warning(f"git statusの取得に失敗しました: {e}")
            return f"git statusの取得に失敗しました: {e}"

    def get_diff(self, repo_path: Path, file_path: Path | None = None) -> str:
        """
        差分を取得する。

        Args:
            repo_path: リポジトリのルートパス
            file_path: 特定ファイルの差分を取得する場合はそのパス

        Returns:
            git diffの出力文字列
        """
        try:
            if HAS_GITPYTHON:
                repo = git.Repo(str(repo_path), search_parent_directories=True)
                # コミットが存在しない（初回コミット前）場合は空文字を返す
                if not repo.head.is_valid():
                    return "（コミットがまだありません）"
                if file_path:
                    if file_path.is_absolute():
                        rel_path = str(file_path.relative_to(repo_path))
                    else:
                        rel_path = str(file_path)
                    return repo.git.diff("HEAD", rel_path)
                else:
                    return repo.git.diff("HEAD")
            else:
                cmd = ["diff", "HEAD"]
                if file_path:
                    if file_path.is_absolute():
                        rel_path = str(file_path.relative_to(repo_path))
                    else:
                        rel_path = str(file_path)
                    cmd.append(rel_path)
                result = self._run_git(repo_path, cmd, check=False)
                return result.stdout
        except Exception as e:
            logger.warning(f"git diffの取得に失敗しました: {e}")
            return "（差分の取得に失敗しました）"

    def get_log(self, repo_path: Path, max_count: int = 20) -> list[dict[str, str]]:
        """
        コミット履歴を取得する。

        Args:
            repo_path: リポジトリのルートパス
            max_count: 取得する最大コミット数

        Returns:
            コミット情報のリスト（hash, message, author, date）
        """
        try:
            if HAS_GITPYTHON:
                repo = git.Repo(str(repo_path), search_parent_directories=True)
                # HEADが存在しない（初回コミット前）場合は空リストを返す
                if not repo.head.is_valid():
                    return []
                commits = []
                for commit in list(repo.iter_commits(max_count=max_count)):
                    commits.append({
                        "hash": commit.hexsha[:8],
                        "message": commit.message.strip().split("\n")[0],
                        "author": str(commit.author),
                        "date": commit.committed_datetime.strftime("%Y-%m-%d %H:%M"),
                    })
                return commits
            else:
                result = self._run_git(
                    repo_path,
                    ["log", f"--max-count={max_count}", "--pretty=format:%h|%s|%an|%ci"],
                    check=False,
                )
                if result.returncode != 0:
                    return []
                commits = []
                for line in result.stdout.splitlines():
                    if line.strip():
                        parts = line.split("|", 3)
                        if len(parts) == 4:
                            commits.append({
                                "hash": parts[0],
                                "message": parts[1],
                                "author": parts[2],
                                "date": parts[3][:16],
                            })
                return commits
        except Exception as e:
            logger.warning(f"git logの取得に失敗しました: {e}")
            return []

    def get_current_branch(self, repo_path: Path) -> str:
        """
        現在のブランチ名を取得する。

        Args:
            repo_path: リポジトリのルートパス

        Returns:
            ブランチ名（取得できない場合は"unknown"）
        """
        try:
            if HAS_GITPYTHON:
                repo = git.Repo(str(repo_path), search_parent_directories=True)
                # HEADが未解決（コミットなし）の場合はデフォルトブランチ名を返す
                if not repo.head.is_valid():
                    return "(no commits yet)"
                return repo.active_branch.name
            else:
                result = self._run_git(repo_path, ["branch", "--show-current"], check=False)
                return result.stdout.strip() or "unknown"
        except Exception as e:
            logger.warning(f"ブランチ名の取得に失敗しました: {e}")
            return "unknown"

    def get_recent_log_text(self, repo_path: Path, max_count: int = 5) -> str:
        """
        最近のコミット履歴をテキスト形式で取得する（コンテキスト注入用）。

        Args:
            repo_path: リポジトリのルートパス
            max_count: 取得する最大コミット数

        Returns:
            コミット履歴のテキスト
        """
        commits = self.get_log(repo_path, max_count)
        if not commits:
            return "（コミット履歴なし）"

        lines = []
        for commit in commits:
            lines.append(f"  {commit['hash']} {commit['date']} - {commit['message']}")
        return "\n".join(lines)

    def _run_git(
        self,
        cwd: Path,
        args: list[str],
        check: bool = True,
    ) -> subprocess.CompletedProcess:
        """
        gitコマンドをsubprocessで実行する（内部ヘルパー）。

        Args:
            cwd: 作業ディレクトリ
            args: gitコマンド引数のリスト
            check: エラーチェックを行うかどうか

        Returns:
            CompletedProcessオブジェクト

        Raises:
            GitOperationError: コマンドが失敗した場合（check=Trueの場合）
        """
        cmd = ["git"] + args
        logger.debug(f"gitコマンドを実行: {' '.join(cmd)}")

        try:
            result = subprocess.run(
                cmd,
                cwd=str(cwd),
                capture_output=True,
                text=True,
                check=False,
            )

            if check and result.returncode != 0:
                error_msg = result.stderr.strip() or result.stdout.strip()
                raise GitOperationError(
                    f"git {args[0] if args else 'unknown'}",
                    error_msg,
                )

            return result

        except FileNotFoundError as e:
            raise GitOperationError("git", "gitコマンドが見つかりません。gitをインストールしてください。") from e
        except OSError as e:
            raise GitOperationError(f"git {args[0] if args else 'unknown'}", str(e)) from e

    def configure_user(self, repo_path: Path, name: str, email: str) -> None:
        """
        リポジトリのgitユーザー設定を行う。

        Args:
            repo_path: リポジトリのルートパス
            name: ユーザー名
            email: メールアドレス
        """
        try:
            if HAS_GITPYTHON:
                repo = git.Repo(str(repo_path), search_parent_directories=True)
                with repo.config_writer() as config:
                    config.set_value("user", "name", name)
                    config.set_value("user", "email", email)
            else:
                self._run_git(repo_path, ["config", "user.name", name])
                self._run_git(repo_path, ["config", "user.email", email])
            logger.debug(f"gitユーザー設定を行いました: {name} <{email}>")
        except GitOperationError:
            raise
        except Exception as e:
            raise GitOperationError("git config", str(e)) from e
