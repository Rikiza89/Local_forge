"""
モデルセレクターウィジェット

Ollamaモデルを選択するためのttk.Comboboxウィジェット。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable, Optional


class ModelSelector(ttk.Frame):
    """
    Ollamaモデル選択ウィジェット。

    ttk.Comboboxを使用してOllamaの利用可能なモデルを表示・選択する。
    """

    def __init__(
        self,
        parent: tk.Widget,
        model_var: tk.StringVar,
        on_model_change: Optional[Callable[[str], None]] = None,
        on_refresh: Optional[Callable[[], None]] = None,
        is_generating_var: Optional[tk.BooleanVar] = None,
        **kwargs,
    ) -> None:
        """
        ModelSelectorを初期化する。

        Args:
            parent: 親ウィジェット
            model_var: 選択されたモデル名を保持するStringVar
            on_model_change: モデル変更時のコールバック
            on_refresh: モデル一覧更新時のコールバック
            is_generating_var: 生成中かどうかを示すBooleanVar
            **kwargs: ttk.Frameに渡す追加引数
        """
        super().__init__(parent, **kwargs)
        self._model_var = model_var
        self._on_model_change = on_model_change
        self._on_refresh = on_refresh
        self._is_generating_var = is_generating_var

        self._build_ui()

    def _build_ui(self) -> None:
        """UIコンポーネントを構築する"""
        # ラベル
        label = ttk.Label(self, text="モデル:")
        label.pack(side=tk.LEFT, padx=(0, 5))

        # コンボボックス
        self._combobox = ttk.Combobox(
            self,
            textvariable=self._model_var,
            state="readonly",
            width=20,
        )
        self._combobox.pack(side=tk.LEFT, padx=(0, 5))
        self._combobox.bind("<<ComboboxSelected>>", self._on_selection_changed)

        # 更新ボタン
        self._refresh_btn = ttk.Button(
            self,
            text="⟳",
            width=3,
            command=self._on_refresh_clicked,
        )
        self._refresh_btn.pack(side=tk.LEFT)

    def set_models(self, models: list[str]) -> None:
        """
        利用可能なモデルの一覧を設定する。

        Args:
            models: モデル名のリスト（ソート済み）
        """
        self._combobox["values"] = models

        # 現在の選択値が一覧に存在するか確認
        current = self._model_var.get()
        if models and (not current or current not in models):
            # 最初のモデルを選択
            self._model_var.set(models[0])
        elif not models:
            self._model_var.set("")

    def set_loading(self, loading: bool) -> None:
        """
        ローディング状態を設定する。

        Args:
            loading: ローディング中の場合はTrue
        """
        if loading:
            self._combobox.configure(state="disabled")
            self._refresh_btn.configure(state="disabled", text="...")
        else:
            self._combobox.configure(state="readonly")
            self._refresh_btn.configure(state="normal", text="⟳")

    def _on_selection_changed(self, event: tk.Event) -> None:
        """
        コンボボックスの選択が変更された時の処理。

        生成中の場合は確認ダイアログを表示する。

        Args:
            event: Tkinterイベント
        """
        # 生成中の場合は警告を表示
        if self._is_generating_var and self._is_generating_var.get():
            result = messagebox.askokcancel(
                "モデル変更の確認",
                "現在ファイルを生成中です。\nモデルを変更してもよいですか？\n（進行中の生成には影響しません）",
                parent=self,
            )
            if not result:
                return

        selected = self._model_var.get()
        if self._on_model_change and selected:
            self._on_model_change(selected)

    def _on_refresh_clicked(self) -> None:
        """更新ボタンがクリックされた時の処理"""
        if self._on_refresh:
            self._on_refresh()

    def get_selected_model(self) -> str:
        """
        選択されているモデル名を取得する。

        Returns:
            選択されているモデル名
        """
        return self._model_var.get()
