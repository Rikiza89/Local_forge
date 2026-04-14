"""
カスタム例外クラス群

LocalForgeアプリケーション全体で使用するカスタム例外を定義するモジュール。
各例外は特定のエラーシナリオに対応し、適切なエラーメッセージを提供する。
"""


class LocalForgeError(Exception):
    """LocalForgeアプリケーションの基底例外クラス"""

    def __init__(self, message: str, details: str = "") -> None:
        """
        基底例外を初期化する。

        Args:
            message: エラーメッセージ
            details: 詳細情報（オプション）
        """
        super().__init__(message)
        self.message = message
        self.details = details

    def __str__(self) -> str:
        if self.details:
            return f"{self.message}\n詳細: {self.details}"
        return self.message


class OllamaConnectionError(LocalForgeError):
    """Ollamaサーバーへの接続に失敗した場合の例外"""

    def __init__(self, url: str, cause: str = "") -> None:
        """
        Ollama接続エラーを初期化する。

        Args:
            url: 接続を試みたURL
            cause: 接続失敗の原因
        """
        message = f"Ollamaサーバーに接続できません: {url}"
        super().__init__(message, cause)
        self.url = url


class OllamaModelNotFoundError(LocalForgeError):
    """指定されたOllamaモデルが見つからない場合の例外"""

    def __init__(self, model_name: str) -> None:
        """
        モデル未検出エラーを初期化する。

        Args:
            model_name: 見つからなかったモデル名
        """
        message = f"Ollamaモデルが見つかりません: {model_name}"
        super().__init__(message)
        self.model_name = model_name


class PlanParseError(LocalForgeError):
    """生成プランのJSONパースに失敗した場合の例外"""

    def __init__(self, raw_content: str, cause: str = "") -> None:
        """
        プランパースエラーを初期化する。

        Args:
            raw_content: パースに失敗した生のコンテンツ
            cause: パース失敗の原因
        """
        message = "生成プランのJSONパースに失敗しました"
        super().__init__(message, cause)
        self.raw_content = raw_content


class FileWriteError(LocalForgeError):
    """ファイル書き込みに失敗した場合の例外"""

    def __init__(self, file_path: str, cause: str = "") -> None:
        """
        ファイル書き込みエラーを初期化する。

        Args:
            file_path: 書き込みに失敗したファイルパス
            cause: 書き込み失敗の原因
        """
        message = f"ファイルの書き込みに失敗しました: {file_path}"
        super().__init__(message, cause)
        self.file_path = file_path


class GitOperationError(LocalForgeError):
    """git操作に失敗した場合の例外"""

    def __init__(self, operation: str, cause: str = "") -> None:
        """
        git操作エラーを初期化する。

        Args:
            operation: 失敗したgit操作名
            cause: 操作失敗の原因
        """
        message = f"git操作に失敗しました: {operation}"
        super().__init__(message, cause)
        self.operation = operation


class ContextUpdateError(LocalForgeError):
    """コンテキスト更新に失敗した場合の例外"""

    def __init__(self, cause: str = "") -> None:
        """
        コンテキスト更新エラーを初期化する。

        Args:
            cause: 更新失敗の原因
        """
        message = "context.mdの更新に失敗しました"
        super().__init__(message, cause)
