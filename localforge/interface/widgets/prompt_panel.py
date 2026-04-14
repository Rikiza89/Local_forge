"""
プロンプト入力パネルウィジェット

ユーザーのプロンプト入力エリアと生成制御ボタンを提供するウィジェット。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional


class PromptPanel(ttk.Frame):
    """
    プロンプト入力パネルウィジェット。

    ユーザーが自然言語でプロジェクトの要件を記述するための入力エリアと、
    プラン生成・クリアボタンを提供する。
    """

    def __init__(
        self,
        parent: tk.Widget,
        on_generate_plan: Optional[Callable[[str], None]] = None,
        on_clear: Optional[Callable[[], None]] = None,
        is_generating_var: Optional[tk.BooleanVar] = None,
        **kwargs,
    ) -> None:
        """
        PromptPanelを初期化する。

        Args:
            parent: 親ウィジェット
            on_generate_plan: プラン生成ボタンクリック時のコールバック（プロンプトテキストを受け取る）
            on_clear: クリアボタンクリック時のコールバック
            is_generating_var: 生成中かどうかを示すBooleanVar
            **kwargs: ttk.Frameに渡す追加引数
        """
        super().__init__(parent, **kwargs)
        self._on_generate_plan = on_generate_plan
        self._on_clear = on_clear
        self._is_generating_var = is_generating_var

        self._build_ui()

    def _build_ui(self) -> None:
        """UIコンポーネントを構築する"""
        # ラベル（上部に固定）
        label = ttk.Label(self, text="プロジェクト要件を記述してください:", font=("", 10, "bold"))
        label.pack(side=tk.TOP, anchor=tk.W, padx=5, pady=(5, 2))

        # ボタンエリア（下部に固定 — テキストエリアより先にpackして常に表示する）
        btn_frame = ttk.Frame(self)
        btn_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=5, pady=5)

        # プラン生成ボタン
        self._generate_btn = ttk.Button(
            btn_frame,
            text="プランを生成",
            command=self._on_generate_clicked,
        )
        self._generate_btn.pack(side=tk.LEFT, padx=(0, 5))

        # クリアボタン
        self._clear_btn = ttk.Button(
            btn_frame,
            text="クリア",
            command=self._on_clear_clicked,
        )
        self._clear_btn.pack(side=tk.LEFT)

        # テキスト入力エリア（残りのスペースを埋める）
        text_frame = ttk.Frame(self)
        text_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=5)

        scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL)
        self._text = tk.Text(
            text_frame,
            wrap=tk.WORD,
            yscrollcommand=scrollbar.set,
            font=("", 11),
            relief=tk.FLAT,
            borderwidth=1,
            height=4,
        )
        scrollbar.config(command=self._text.yview)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self._text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # プレースホルダーテキストを設定
        self._placeholder = "例: Pythonで簡単なTODOアプリを作ってください。\n" \
                            "REST APIとSQLiteデータベースを使い、CRUD操作をサポートしてください。"
        self._set_placeholder()
        self._text.bind("<FocusIn>", self._on_focus_in)
        self._text.bind("<FocusOut>", self._on_focus_out)

        # 生成中フラグの監視
        if self._is_generating_var is not None:
            self._is_generating_var.trace_add("write", self._on_generating_changed)

    def get_prompt(self) -> str:
        """
        入力されたプロンプトテキストを取得する。

        Returns:
            プロンプトテキスト（プレースホルダーの場合は空文字列）
        """
        content = self._text.get("1.0", tk.END).strip()
        if content == self._placeholder.strip():
            return ""
        return content

    def set_prompt(self, text: str) -> None:
        """
        プロンプトテキストを設定する。

        Args:
            text: 設定するテキスト
        """
        self._text.delete("1.0", tk.END)
        self._text.insert("1.0", text)
        self._text.configure(fg="black")

    def clear(self) -> None:
        """プロンプト入力エリアをクリアしてプレースホルダーを設定する"""
        self._text.delete("1.0", tk.END)
        self._set_placeholder()

    def set_enabled(self, enabled: bool) -> None:
        """
        入力エリアとボタンの有効/無効を設定する。

        Args:
            enabled: 有効にする場合はTrue
        """
        state = "normal" if enabled else "disabled"
        self._text.configure(state=state)
        self._generate_btn.configure(state=state)
        self._clear_btn.configure(state=state)

    def _set_placeholder(self) -> None:
        """プレースホルダーテキストを設定する"""
        self._text.delete("1.0", tk.END)
        self._text.insert("1.0", self._placeholder)
        self._text.configure(fg="gray")

    def _on_focus_in(self, event: tk.Event) -> None:
        """
        テキストエリアにフォーカスが当たった時の処理。

        プレースホルダーが表示されている場合はクリアする。

        Args:
            event: Tkinterイベント
        """
        current = self._text.get("1.0", tk.END).strip()
        if current == self._placeholder.strip():
            self._text.delete("1.0", tk.END)
            self._text.configure(fg="black")

    def _on_focus_out(self, event: tk.Event) -> None:
        """
        テキストエリアからフォーカスが外れた時の処理。

        空の場合はプレースホルダーを設定する。

        Args:
            event: Tkinterイベント
        """
        content = self._text.get("1.0", tk.END).strip()
        if not content:
            self._set_placeholder()

    def _on_generate_clicked(self) -> None:
        """プラン生成ボタンがクリックされた時の処理"""
        prompt = self.get_prompt()
        if not prompt:
            return

        if self._on_generate_plan:
            self._on_generate_plan(prompt)

    def _on_clear_clicked(self) -> None:
        """クリアボタンがクリックされた時の処理"""
        self.clear()
        if self._on_clear:
            self._on_clear()

    def _on_generating_changed(self, *args) -> None:
        """生成中フラグが変更された時の処理"""
        if self._is_generating_var is not None:
            generating = self._is_generating_var.get()
            self.set_enabled(not generating)
