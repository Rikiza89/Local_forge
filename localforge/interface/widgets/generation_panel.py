"""
生成パネルウィジェット

ファイル生成のストリーミング出力と進捗を表示するウィジェット。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional


class GenerationPanel(ttk.Frame):
    """
    ファイル生成パネルウィジェット。

    LLMのストリーミング出力をリアルタイムで表示し、
    進捗バーとキャンセルボタンを提供する。
    """

    def __init__(
        self,
        parent: tk.Widget,
        on_cancel: Optional[Callable[[], None]] = None,
        progress_var: Optional[tk.IntVar] = None,
        progress_max_var: Optional[tk.IntVar] = None,
        progress_label_var: Optional[tk.StringVar] = None,
        **kwargs,
    ) -> None:
        """
        GenerationPanelを初期化する。

        Args:
            parent: 親ウィジェット
            on_cancel: キャンセルボタンクリック時のコールバック
            progress_var: 進捗バーの現在値を保持するIntVar
            progress_max_var: 進捗バーの最大値を保持するIntVar
            progress_label_var: 進捗ラベルを保持するStringVar
            **kwargs: ttk.Frameに渡す追加引数
        """
        super().__init__(parent, **kwargs)
        self._on_cancel = on_cancel
        self._progress_var = progress_var
        self._progress_max_var = progress_max_var
        self._progress_label_var = progress_label_var

        self._build_ui()

    def _build_ui(self) -> None:
        """UIコンポーネントを構築する"""
        # 上部コントロールバー
        control_frame = ttk.Frame(self)
        control_frame.pack(fill=tk.X, padx=5, pady=(5, 0))

        ttk.Label(control_frame, text="生成出力", font=("", 10, "bold")).pack(side=tk.LEFT)

        # キャンセルボタン
        self._cancel_btn = ttk.Button(
            control_frame,
            text="⏹ キャンセル",
            command=self._on_cancel_clicked,
            state="disabled",
        )
        self._cancel_btn.pack(side=tk.RIGHT, padx=2)

        # クリアボタン
        self._clear_btn = ttk.Button(
            control_frame,
            text="クリア",
            command=self.clear_output,
        )
        self._clear_btn.pack(side=tk.RIGHT, padx=2)

        # 進捗エリア
        progress_frame = ttk.Frame(self)
        progress_frame.pack(fill=tk.X, padx=5, pady=2)

        # 進捗バー
        if self._progress_var is not None and self._progress_max_var is not None:
            self._progress = ttk.Progressbar(
                progress_frame,
                variable=self._progress_var,
                maximum=100,
                mode="determinate",
            )
            self._progress.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))

            # 進捗バーの最大値を動的に更新
            if self._progress_max_var:
                self._progress_max_var.trace_add("write", self._update_progress_max)
        else:
            self._progress = ttk.Progressbar(progress_frame, mode="indeterminate")
            self._progress.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))

        # 進捗ラベル
        if self._progress_label_var is not None:
            self._progress_label = ttk.Label(
                progress_frame,
                textvariable=self._progress_label_var,
                width=12,
                anchor=tk.E,
            )
        else:
            self._progress_label = ttk.Label(progress_frame, text="", width=12, anchor=tk.E)

        self._progress_label.pack(side=tk.RIGHT)

        # テキスト出力エリア（タグベースカラーリング）
        text_frame = ttk.Frame(self)
        text_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=(2, 5))

        v_scrollbar = ttk.Scrollbar(text_frame, orient=tk.VERTICAL)
        h_scrollbar = ttk.Scrollbar(text_frame, orient=tk.HORIZONTAL)

        self._output = tk.Text(
            text_frame,
            wrap=tk.NONE,
            font=("Courier", 10),
            yscrollcommand=v_scrollbar.set,
            xscrollcommand=h_scrollbar.set,
            relief=tk.FLAT,
            state=tk.DISABLED,
            background="#1e1e1e",
            foreground="#d4d4d4",
            insertbackground="white",
        )

        # テキストタグの定義（シンタックスハイライト）
        self._output.tag_configure("file_header", foreground="#4ec9b0", font=("Courier", 10, "bold"))
        self._output.tag_configure("success", foreground="#4caf50")
        self._output.tag_configure("error", foreground="#f44747")
        self._output.tag_configure("warning", foreground="#ff9800")
        self._output.tag_configure("info", foreground="#569cd6")
        self._output.tag_configure("separator", foreground="#555555")

        v_scrollbar.config(command=self._output.yview)
        h_scrollbar.config(command=self._output.xview)

        v_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        self._output.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    def append_text(self, text: str, tag: str = "") -> None:
        """
        出力エリアにテキストを追記する（スレッドセーフではないため、UIスレッドから呼ぶこと）。

        Args:
            text: 追記するテキスト
            tag: テキストタグ（"file_header", "success", "error"等）
        """
        self._output.configure(state=tk.NORMAL)
        if tag:
            self._output.insert(tk.END, text, tag)
        else:
            self._output.insert(tk.END, text)
        self._output.see(tk.END)
        self._output.configure(state=tk.DISABLED)

    def append_chunk(self, chunk: str) -> None:
        """
        ストリーミングチャンクを出力エリアに追記する。

        Args:
            chunk: 追記するテキストチャンク
        """
        self.append_text(chunk)

    def start_file_generation(self, file_path: str) -> None:
        """
        ファイル生成開始を出力エリアに表示する。

        Args:
            file_path: 生成を開始するファイルのパス
        """
        self.append_text("\n" + "─" * 60 + "\n", "separator")
        self.append_text(f"📄 生成中: {file_path}\n", "file_header")
        self.append_text("─" * 60 + "\n", "separator")

    def show_file_complete(self, file_path: str) -> None:
        """
        ファイル生成完了を出力エリアに表示する。

        Args:
            file_path: 生成が完了したファイルのパス
        """
        self.append_text(f"\n✅ 完了: {file_path}\n", "success")

    def show_error(self, message: str) -> None:
        """
        エラーメッセージを出力エリアに表示する。

        Args:
            message: エラーメッセージ
        """
        self.append_text(f"\n❌ エラー: {message}\n", "error")

    def show_info(self, message: str) -> None:
        """
        情報メッセージを出力エリアに表示する。

        Args:
            message: 情報メッセージ
        """
        self.append_text(f"ℹ️ {message}\n", "info")

    def show_all_complete(self, completed: int, total: int) -> None:
        """
        全生成完了メッセージを表示する。

        Args:
            completed: 完了したファイル数
            total: 全ファイル数
        """
        self.append_text("\n" + "═" * 60 + "\n", "separator")
        self.append_text(f"🎉 生成完了: {completed}/{total} ファイル\n", "success")
        self.append_text("═" * 60 + "\n", "separator")

    def clear_output(self) -> None:
        """出力エリアをクリアする"""
        self._output.configure(state=tk.NORMAL)
        self._output.delete("1.0", tk.END)
        self._output.configure(state=tk.DISABLED)

    def set_cancel_enabled(self, enabled: bool) -> None:
        """
        キャンセルボタンの有効/無効を設定する。

        Args:
            enabled: 有効にする場合はTrue
        """
        self._cancel_btn.configure(state="normal" if enabled else "disabled")

    def start_progress_animation(self) -> None:
        """不定進捗アニメーションを開始する（プラン生成中などに使用）"""
        if isinstance(self._progress, ttk.Progressbar):
            current_mode = str(self._progress.cget("mode"))
            if current_mode == "indeterminate":
                self._progress.start(50)

    def stop_progress_animation(self) -> None:
        """不定進捗アニメーションを停止する"""
        if isinstance(self._progress, ttk.Progressbar):
            self._progress.stop()

    def reset_progress(self) -> None:
        """進捗バーをリセットする"""
        if self._progress_var is not None:
            self._progress_var.set(0)
        if self._progress_label_var is not None:
            self._progress_label_var.set("")

    def _on_cancel_clicked(self) -> None:
        """キャンセルボタンがクリックされた時の処理"""
        if self._on_cancel:
            self._on_cancel()
        self.set_cancel_enabled(False)

    def _update_progress_max(self, *args) -> None:
        """進捗バーの最大値を更新する"""
        if self._progress_max_var is not None and isinstance(self._progress, ttk.Progressbar):
            self._progress.configure(maximum=max(self._progress_max_var.get(), 1))
