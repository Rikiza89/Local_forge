"""
UIの状態管理

Tkinterのアプリケーション状態をtkinter.StringVar / BooleanVarで管理するモジュール。
"""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, field
from typing import Optional

from localforge.domain.models import GenerationPlan, Project


@dataclass
class AppState:
    """
    アプリケーション全体の状態を管理するデータクラス。

    すべてのTkinterのStringVarとBooleanVarをここで一元管理する。
    """

    # プロジェクト関連の状態
    project: Optional[Project] = field(default=None, repr=False)
    current_plan: Optional[GenerationPlan] = field(default=None, repr=False)

    # Tkinterの変数（初期化後に設定される）
    selected_model: tk.StringVar = field(default=None, repr=False)
    folder_path: tk.StringVar = field(default=None, repr=False)
    status_text: tk.StringVar = field(default=None, repr=False)
    git_branch_text: tk.StringVar = field(default=None, repr=False)
    is_generating: tk.BooleanVar = field(default=None, repr=False)
    is_loading_models: tk.BooleanVar = field(default=None, repr=False)

    # 進捗関連
    progress_value: tk.IntVar = field(default=None, repr=False)
    progress_max: tk.IntVar = field(default=None, repr=False)
    progress_label: tk.StringVar = field(default=None, repr=False)

    def initialize_vars(self, root: tk.Tk) -> None:
        """
        Tkinter変数を初期化する（Tkinterの初期化後に呼び出す）。

        Args:
            root: Tkinterのルートウィンドウ
        """
        self.selected_model = tk.StringVar(root, value="")
        self.folder_path = tk.StringVar(root, value="フォルダが選択されていません")
        self.status_text = tk.StringVar(root, value="準備完了")
        self.git_branch_text = tk.StringVar(root, value="git: 未初期化")
        self.is_generating = tk.BooleanVar(root, value=False)
        self.is_loading_models = tk.BooleanVar(root, value=False)
        self.progress_value = tk.IntVar(root, value=0)
        self.progress_max = tk.IntVar(root, value=100)
        self.progress_label = tk.StringVar(root, value="")

    def set_status(self, message: str) -> None:
        """
        ステータスバーのテキストを更新する。

        Args:
            message: 表示するメッセージ
        """
        if self.status_text is not None:
            self.status_text.set(message)

    def set_git_branch(self, branch: str) -> None:
        """
        gitブランチ表示を更新する。

        Args:
            branch: ブランチ名
        """
        if self.git_branch_text is not None:
            self.git_branch_text.set(f"git: {branch}")

    def update_progress(self, current: int, total: int) -> None:
        """
        進捗バーの値を更新する。

        Args:
            current: 現在の完了数
            total: 全体数
        """
        if self.progress_value is not None and self.progress_max is not None:
            self.progress_max.set(max(total, 1))
            self.progress_value.set(current)

        if self.progress_label is not None:
            self.progress_label.set(f"{current}/{total} ファイル")

    def set_generating(self, generating: bool) -> None:
        """
        生成中フラグを設定する。

        Args:
            generating: 生成中の場合はTrue
        """
        if self.is_generating is not None:
            self.is_generating.set(generating)
