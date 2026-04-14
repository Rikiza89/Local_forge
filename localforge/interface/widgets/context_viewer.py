"""
コンテキストビューアウィジェット

context.mdとGitログを表示するウィジェット。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import scrolledtext, ttk
from typing import Callable, Optional


class ContextViewer(ttk.Frame):
    """
    コンテキストビューアウィジェット。

    context.mdの内容を読み取り専用で表示し、
    gitログをTreeviewで表示する。
    """

    def __init__(
        self,
        parent: tk.Widget,
        on_git_init: Optional[Callable[[], None]] = None,
        on_git_commit_all: Optional[Callable[[], None]] = None,
        on_view_diff: Optional[Callable[[], None]] = None,
        **kwargs,
    ) -> None:
        """
        ContextViewerを初期化する。

        Args:
            parent: 親ウィジェット
            on_git_init: Git Initボタンクリック時のコールバック
            on_git_commit_all: Commit Allボタンクリック時のコールバック
            on_view_diff: View Diffボタンクリック時のコールバック
            **kwargs: ttk.Frameに渡す追加引数
        """
        super().__init__(parent, **kwargs)
        self._on_git_init = on_git_init
        self._on_git_commit_all = on_git_commit_all
        self._on_view_diff = on_view_diff

        self._build_ui()

    def _build_ui(self) -> None:
        """UIコンポーネントを構築する"""
        # 垂直分割パネル
        paned = ttk.PanedWindow(self, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True)

        # 上部: context.mdビューア
        context_frame = ttk.LabelFrame(paned, text="context.md")
        paned.add(context_frame, weight=2)

        # 更新ボタン
        refresh_frame = ttk.Frame(context_frame)
        refresh_frame.pack(fill=tk.X, padx=2, pady=(2, 0))

        self._refresh_context_btn = ttk.Button(
            refresh_frame,
            text="⟳ 更新",
            width=6,
            command=self._on_refresh_context,
        )
        self._refresh_context_btn.pack(side=tk.RIGHT)

        # ScrolledText（読み取り専用）
        self._context_text = scrolledtext.ScrolledText(
            context_frame,
            wrap=tk.WORD,
            font=("", 10),
            state=tk.DISABLED,
            relief=tk.FLAT,
        )
        self._context_text.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        # 下部: Gitログ
        git_frame = ttk.LabelFrame(paned, text="Git Log")
        paned.add(git_frame, weight=1)

        # Gitログ操作ボタン
        git_btn_frame = ttk.Frame(git_frame)
        git_btn_frame.pack(fill=tk.X, padx=2, pady=(2, 0))

        self._git_init_btn = ttk.Button(
            git_btn_frame,
            text="Init",
            width=5,
            command=self._on_git_init_clicked,
        )
        self._git_init_btn.pack(side=tk.LEFT, padx=1)

        self._git_commit_btn = ttk.Button(
            git_btn_frame,
            text="Commit",
            width=7,
            command=self._on_git_commit_clicked,
        )
        self._git_commit_btn.pack(side=tk.LEFT, padx=1)

        self._git_diff_btn = ttk.Button(
            git_btn_frame,
            text="View Diff",
            width=9,
            command=self._on_view_diff_clicked,
        )
        self._git_diff_btn.pack(side=tk.LEFT, padx=1)

        # Gitログのツリービュー
        log_container = ttk.Frame(git_frame)
        log_container.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        log_scroll = ttk.Scrollbar(log_container, orient=tk.VERTICAL)
        self._git_log_tree = ttk.Treeview(
            log_container,
            columns=("hash", "message"),
            show="headings",
            yscrollcommand=log_scroll.set,
            selectmode="browse",
            height=6,
        )
        self._git_log_tree.heading("hash", text="ハッシュ", anchor=tk.W)
        self._git_log_tree.heading("message", text="コミットメッセージ", anchor=tk.W)
        self._git_log_tree.column("hash", width=70, minwidth=60, stretch=False)
        self._git_log_tree.column("message", width=200, minwidth=100)

        log_scroll.config(command=self._git_log_tree.yview)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._git_log_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # コンテキスト更新コールバック（外部から設定される）
        self._on_refresh_context_callback: Optional[Callable[[], None]] = None

    def update_context(self, content: str) -> None:
        """
        context.mdの内容を更新する。

        Args:
            content: 表示するコンテンツ
        """
        self._context_text.configure(state=tk.NORMAL)
        self._context_text.delete("1.0", tk.END)
        self._context_text.insert("1.0", content)
        self._context_text.configure(state=tk.DISABLED)

    def update_git_log(self, commits: list[dict[str, str]]) -> None:
        """
        Gitログを更新する。

        Args:
            commits: コミット情報のリスト（hash, messageのキーを持つ辞書）
        """
        self._git_log_tree.delete(*self._git_log_tree.get_children())
        for commit in commits:
            self._git_log_tree.insert(
                "",
                tk.END,
                values=(commit.get("hash", ""), commit.get("message", "")),
            )

    def set_on_refresh_context(self, callback: Callable[[], None]) -> None:
        """
        コンテキスト更新コールバックを設定する。

        Args:
            callback: 更新時に呼び出すコールバック
        """
        self._on_refresh_context_callback = callback

    def _on_refresh_context(self) -> None:
        """コンテキスト更新ボタンがクリックされた時の処理"""
        if self._on_refresh_context_callback:
            self._on_refresh_context_callback()

    def _on_git_init_clicked(self) -> None:
        """Git Initボタンがクリックされた時の処理"""
        if self._on_git_init:
            self._on_git_init()

    def _on_git_commit_clicked(self) -> None:
        """Commit Allボタンがクリックされた時の処理"""
        if self._on_git_commit_all:
            self._on_git_commit_all()

    def _on_view_diff_clicked(self) -> None:
        """View Diffボタンがクリックされた時の処理"""
        if self._on_view_diff:
            self._on_view_diff()


def show_diff_dialog(parent: tk.Widget, diff_content: str) -> None:
    """
    git diff結果をダイアログで表示する。

    Args:
        parent: 親ウィジェット
        diff_content: 表示するdiff内容
    """
    dialog = tk.Toplevel(parent)
    dialog.title("Git Diff")
    dialog.geometry("900x600")
    dialog.resizable(True, True)

    # ヘッダー
    header = ttk.Label(dialog, text="git diff HEAD", font=("", 10, "bold"))
    header.pack(padx=10, pady=(10, 5), anchor=tk.W)

    # Diffビューア（読み取り専用）
    diff_text = scrolledtext.ScrolledText(
        dialog,
        wrap=tk.NONE,
        font=("Courier", 10),
        state=tk.DISABLED,
        background="#1e1e1e",
        foreground="#d4d4d4",
    )

    # 差分カラーリングタグ
    diff_text.tag_configure("added", foreground="#4caf50")
    diff_text.tag_configure("removed", foreground="#f44747")
    diff_text.tag_configure("header", foreground="#569cd6")

    diff_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 5))

    # 差分コンテンツを挿入（カラーリング付き）
    diff_text.configure(state=tk.NORMAL)
    for line in (diff_content or "（変更なし）").splitlines(keepends=True):
        if line.startswith("+") and not line.startswith("+++"):
            diff_text.insert(tk.END, line, "added")
        elif line.startswith("-") and not line.startswith("---"):
            diff_text.insert(tk.END, line, "removed")
        elif line.startswith("@@") or line.startswith("diff ") or line.startswith("index "):
            diff_text.insert(tk.END, line, "header")
        else:
            diff_text.insert(tk.END, line)
    diff_text.configure(state=tk.DISABLED)

    # 閉じるボタン
    close_btn = ttk.Button(dialog, text="閉じる", command=dialog.destroy)
    close_btn.pack(pady=(0, 10))
