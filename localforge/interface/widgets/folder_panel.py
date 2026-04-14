"""
フォルダパネルウィジェット

ファイルツリービューを表示するTkinterウィジェット。
ttk.Treeviewを使用してプロジェクトのファイル構造を表示する。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from localforge.domain.models import FileNode


class FolderPanel(ttk.Frame):
    """
    ファイルツリーパネルウィジェット。

    プロジェクトのファイル構造をttk.Treeviewで表示する。
    右クリックコンテキストメニューで再生成オプションを提供する。
    """

    def __init__(
        self,
        parent: tk.Widget,
        on_regenerate: Optional[Callable[[str], None]] = None,
        **kwargs,
    ) -> None:
        """
        FolderPanelを初期化する。

        Args:
            parent: 親ウィジェット
            on_regenerate: ファイル再生成コールバック（ファイルパスを受け取る）
            **kwargs: ttk.Frameに渡す追加引数
        """
        super().__init__(parent, **kwargs)
        self._on_regenerate = on_regenerate
        self._file_path_map: dict[str, str] = {}  # ツリーアイテムID → ファイルパスのマップ

        self._build_ui()

    def _build_ui(self) -> None:
        """UIコンポーネントを構築する"""
        # ラベル
        label = ttk.Label(self, text="ファイルツリー", font=("", 10, "bold"))
        label.pack(side=tk.TOP, anchor=tk.W, padx=5, pady=(5, 0))

        # ツリービューのフレーム（スクロールバー付き）
        tree_frame = ttk.Frame(self)
        tree_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # スクロールバー
        v_scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL)
        h_scrollbar = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL)

        # ツリービュー
        self._tree = ttk.Treeview(
            tree_frame,
            yscrollcommand=v_scrollbar.set,
            xscrollcommand=h_scrollbar.set,
            selectmode="browse",
        )
        self._tree.heading("#0", text="ファイル", anchor=tk.W)
        self._tree.column("#0", minwidth=150, stretch=True)

        # スクロールバーの配置
        v_scrollbar.config(command=self._tree.yview)
        h_scrollbar.config(command=self._tree.xview)

        v_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        h_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        self._tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 右クリックコンテキストメニュー
        self._context_menu = tk.Menu(self, tearoff=0)
        self._context_menu.add_command(
            label="新しい指示で再生成...",
            command=self._on_regenerate_clicked,
        )

        # イベントバインド
        self._tree.bind("<Button-3>", self._show_context_menu)
        self._tree.bind("<Button-2>", self._show_context_menu)  # macOS対応

    def refresh(self, file_node: FileNode) -> None:
        """
        ファイルツリーを更新する。

        Args:
            file_node: ツリーのルートファイルノード
        """
        # 既存のアイテムをクリア
        self._tree.delete(*self._tree.get_children())
        self._file_path_map.clear()

        # ルートノードを追加
        self._insert_node("", file_node, "")

    def _insert_node(self, parent_id: str, node: FileNode, parent_path: str) -> str:
        """
        ファイルノードをツリーに挿入する（再帰的）。

        Args:
            parent_id: 親アイテムのID
            node: 挿入するFileNode
            parent_path: 親のパス（相対）

        Returns:
            挿入されたアイテムのID
        """
        # アイコンとテキスト
        if node.is_dir:
            icon = "📁"
            open_icon = "📂"
        else:
            icon = self._get_file_icon(node.name)
            open_icon = icon

        # ツリーアイテムを挿入
        item_id = self._tree.insert(
            parent_id,
            tk.END,
            text=f"  {icon} {node.name}",
            open=True if parent_id == "" else False,
        )

        # パスマップに登録
        if parent_path:
            full_path = f"{parent_path}/{node.name}"
        else:
            full_path = node.name

        if not node.is_dir:
            # ファイルの場合のみパスを記録（ルートのパスを除く）
            self._file_path_map[item_id] = str(node.path)

        # 子ノードを再帰的に挿入
        for child in node.children:
            self._insert_node(item_id, child, full_path)

        return item_id

    def _get_file_icon(self, filename: str) -> str:
        """
        ファイル名に基づいてアイコン文字を返す。

        Args:
            filename: ファイル名

        Returns:
            アイコン文字
        """
        # 拡張子に基づくアイコンマッピング
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

        icon_map = {
            "py": "🐍",
            "js": "📜",
            "ts": "📜",
            "jsx": "⚛️",
            "tsx": "⚛️",
            "html": "🌐",
            "css": "🎨",
            "json": "📋",
            "md": "📝",
            "txt": "📄",
            "yaml": "⚙️",
            "yml": "⚙️",
            "toml": "⚙️",
            "sh": "💻",
            "bat": "💻",
            "sql": "🗄️",
            "db": "🗄️",
            "png": "🖼️",
            "jpg": "🖼️",
            "gif": "🖼️",
            "svg": "🖼️",
            "dockerfile": "🐳",
            "gitignore": "🔧",
            "env": "🔑",
        }

        return icon_map.get(extension, "📄")

    def _show_context_menu(self, event: tk.Event) -> None:
        """
        右クリックコンテキストメニューを表示する。

        Args:
            event: マウスイベント
        """
        # クリックされたアイテムを選択
        item_id = self._tree.identify_row(event.y)
        if not item_id:
            return

        self._tree.selection_set(item_id)

        # ファイルの場合のみメニューを表示（ディレクトリは除く）
        if item_id in self._file_path_map:
            self._context_menu.post(event.x_root, event.y_root)

    def _on_regenerate_clicked(self) -> None:
        """再生成メニューアイテムがクリックされた時の処理"""
        selection = self._tree.selection()
        if not selection:
            return

        item_id = selection[0]
        if item_id in self._file_path_map and self._on_regenerate:
            file_path = self._file_path_map[item_id]
            self._on_regenerate(file_path)

    def get_selected_file_path(self) -> Optional[str]:
        """
        選択されているファイルのパスを取得する。

        Returns:
            選択されているファイルのパス（選択なしの場合はNone）
        """
        selection = self._tree.selection()
        if not selection:
            return None

        item_id = selection[0]
        return self._file_path_map.get(item_id)
