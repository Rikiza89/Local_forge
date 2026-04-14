"""
プランビューアウィジェット

生成プランの表示・承認・編集・却下のUIを提供するウィジェット。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import scrolledtext, ttk
from typing import Callable, Optional

from localforge.domain.models import GenerationPlan


class PlanViewer(ttk.Frame):
    """
    生成プランビューアウィジェット。

    LLMが生成したプロジェクト計画をツリービューとJSONエディタで表示し、
    承認・編集・却下の操作を提供する。
    """

    def __init__(
        self,
        parent: tk.Widget,
        on_approve: Optional[Callable[[GenerationPlan], None]] = None,
        on_edit_resubmit: Optional[Callable[[str], None]] = None,
        on_reject: Optional[Callable[[], None]] = None,
        **kwargs,
    ) -> None:
        """
        PlanViewerを初期化する。

        Args:
            parent: 親ウィジェット
            on_approve: 承認ボタンクリック時のコールバック（GenerationPlanを受け取る）
            on_edit_resubmit: 編集・再提出ボタンクリック時のコールバック（JSON文字列を受け取る）
            on_reject: 却下ボタンクリック時のコールバック
            **kwargs: ttk.Frameに渡す追加引数
        """
        super().__init__(parent, **kwargs)
        self._on_approve = on_approve
        self._on_edit_resubmit = on_edit_resubmit
        self._on_reject = on_reject
        self._current_plan: Optional[GenerationPlan] = None

        self._build_ui()
        self._set_no_plan_state()

    def _build_ui(self) -> None:
        """UIコンポーネントを構築する"""
        # 上部パネル: プラン情報と承認ボタン
        top_frame = ttk.Frame(self)
        top_frame.pack(fill=tk.X, padx=5, pady=(5, 0))

        ttk.Label(top_frame, text="生成プラン", font=("", 10, "bold")).pack(side=tk.LEFT)

        # ボタングループ（右寄せ）
        btn_frame = ttk.Frame(top_frame)
        btn_frame.pack(side=tk.RIGHT)

        self._approve_btn = ttk.Button(
            btn_frame,
            text="✅ 承認して生成",
            command=self._on_approve_clicked,
        )
        self._approve_btn.pack(side=tk.LEFT, padx=2)

        self._edit_btn = ttk.Button(
            btn_frame,
            text="✏️ 編集・再提出",
            command=self._on_edit_clicked,
        )
        self._edit_btn.pack(side=tk.LEFT, padx=2)

        self._reject_btn = ttk.Button(
            btn_frame,
            text="❌ 却下",
            command=self._on_reject_clicked,
        )
        self._reject_btn.pack(side=tk.LEFT, padx=2)

        # 垂直分割パネル
        paned = ttk.PanedWindow(self, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 上部: ファイルツリービュー
        tree_frame = ttk.LabelFrame(paned, text="ファイル一覧")
        paned.add(tree_frame, weight=1)

        # ファイルツリービュー
        tree_container = ttk.Frame(tree_frame)
        tree_container.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        tree_scroll = ttk.Scrollbar(tree_container, orient=tk.VERTICAL)
        self._file_tree = ttk.Treeview(
            tree_container,
            columns=("path", "description"),
            show="headings",
            yscrollcommand=tree_scroll.set,
            selectmode="browse",
        )
        self._file_tree.heading("path", text="ファイルパス", anchor=tk.W)
        self._file_tree.heading("description", text="説明", anchor=tk.W)
        self._file_tree.column("path", width=250, minwidth=150)
        self._file_tree.column("description", width=400, minwidth=200)

        tree_scroll.config(command=self._file_tree.yview)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._file_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 下部: JSONエディタ
        json_frame = ttk.LabelFrame(paned, text="JSON（編集可能）")
        paned.add(json_frame, weight=1)

        self._json_editor = scrolledtext.ScrolledText(
            json_frame,
            wrap=tk.WORD,
            font=("Courier", 10),
            relief=tk.FLAT,
        )
        self._json_editor.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

    def show_plan(self, plan: GenerationPlan) -> None:
        """
        生成プランを表示する。

        Args:
            plan: 表示するGenerationPlan
        """
        self._current_plan = plan

        # ファイルツリービューをクリアして更新
        self._file_tree.delete(*self._file_tree.get_children())
        for plan_file in plan.files:
            self._file_tree.insert(
                "",
                tk.END,
                values=(plan_file.path, plan_file.description),
            )

        # JSONエディタを有効化してから更新（_set_no_plan_stateでdisabledになっているため）
        self._json_editor.configure(state="normal")
        self._json_editor.delete("1.0", tk.END)
        self._json_editor.insert("1.0", plan.to_json())

        # ボタンを有効化
        self._approve_btn.configure(state="normal")
        self._edit_btn.configure(state="normal")
        self._reject_btn.configure(state="normal")

    def clear(self) -> None:
        """プランビューアをクリアする"""
        self._current_plan = None
        self._file_tree.delete(*self._file_tree.get_children())
        self._json_editor.delete("1.0", tk.END)
        self._set_no_plan_state()

    def get_json_content(self) -> str:
        """
        JSONエディタの内容を取得する。

        Returns:
            JSONエディタの内容
        """
        return self._json_editor.get("1.0", tk.END).strip()

    def _set_no_plan_state(self) -> None:
        """プランが存在しない初期状態に設定する"""
        self._approve_btn.configure(state="disabled")
        self._edit_btn.configure(state="disabled")
        self._reject_btn.configure(state="disabled")
        self._json_editor.delete("1.0", tk.END)
        self._json_editor.insert("1.0", "（プランがまだ生成されていません）")
        self._json_editor.configure(state="disabled")

    def _on_approve_clicked(self) -> None:
        """承認ボタンがクリックされた時の処理"""
        if self._current_plan and self._on_approve:
            self._on_approve(self._current_plan)

    def _on_edit_clicked(self) -> None:
        """編集・再提出ボタンがクリックされた時の処理"""
        json_content = self.get_json_content()
        if json_content and self._on_edit_resubmit:
            self._on_edit_resubmit(json_content)

    def _on_reject_clicked(self) -> None:
        """却下ボタンがクリックされた時の処理"""
        self.clear()
        if self._on_reject:
            self._on_reject()
