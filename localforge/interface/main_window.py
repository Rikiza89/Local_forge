"""
Tkinterメインウィンドウ

LocalForgeアプリケーションのメインウィンドウを定義するモジュール。
すべてのウィジェットを統合し、UIイベントとサービス層を橋渡しする。
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Optional

from localforge.application.context_service import ContextService
from localforge.application.generation_service import (
    EVENT_ALL_DONE,
    EVENT_CHUNK,
    EVENT_ERROR,
    EVENT_FILE_DONE,
    EVENT_FILE_START,
    EVENT_PLAN_DONE,
    EVENT_PROGRESS,
    EVENT_STATUS,
    GenerationEvent,
    GenerationService,
)
from localforge.application.project_service import ProjectService
from localforge.domain.exceptions import (
    LocalForgeError,
    OllamaConnectionError,
    PlanParseError,
)
from localforge.domain.models import GenerationPlan, GlobalPreferences, Project
from localforge.infrastructure.filesystem_adapter import FileSystemAdapter
from localforge.infrastructure.git_adapter import GitAdapter
from localforge.infrastructure.ollama_client import OllamaClient
from localforge.interface.state import AppState
from localforge.interface.widgets.context_viewer import ContextViewer, show_diff_dialog
from localforge.interface.widgets.folder_panel import FolderPanel
from localforge.interface.widgets.generation_panel import GenerationPanel
from localforge.interface.widgets.model_selector import ModelSelector
from localforge.interface.widgets.plan_viewer import PlanViewer
from localforge.interface.widgets.prompt_panel import PromptPanel

# ロガーの設定
logger = logging.getLogger(__name__)

# グローバル設定ファイルのパス
PREFS_PATH = Path.home() / ".localforge_prefs.json"

# キューポーリング間隔（ミリ秒）
QUEUE_POLL_INTERVAL_MS = 50


class MainWindow:
    """
    LocalForgeアプリケーションのメインウィンドウクラス。

    Tkinterのメインウィンドウを管理し、すべてのウィジェットとサービスを統合する。
    """

    def __init__(self) -> None:
        """MainWindowを初期化する"""
        # Tkinterルートウィンドウを作成
        self._root = tk.Tk()
        self._root.title("LocalForge — AI Code Generation IDE")
        self._root.minsize(900, 600)

        # 状態管理オブジェクトを初期化
        self._state = AppState()
        self._state.initialize_vars(self._root)

        # UIキューの初期化
        self._ui_queue: queue.Queue = queue.Queue()

        # インフラストラクチャの初期化
        self._fs = FileSystemAdapter()
        self._git = GitAdapter()
        self._ollama = OllamaClient()

        # サービスの初期化
        self._context_svc = ContextService(self._ollama, self._fs, self._git)
        self._project_svc = ProjectService(self._fs, self._git)
        self._generation_svc = GenerationService(
            self._ollama, self._fs, self._git, self._context_svc
        )

        # グローバル設定のロード
        self._prefs = self._load_preferences()

        # UIを構築
        self._build_ui()

        # ウィンドウ設定を復元
        self._restore_window_geometry()

        # ウィンドウ閉じるイベントのバインド
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

        logger.info("MainWindowを初期化しました")

    def run(self) -> None:
        """アプリケーションを起動する"""
        # 起動時にフォルダ選択を強制
        self._root.after(100, self._on_startup)
        self._root.mainloop()

    def _build_ui(self) -> None:
        """UIコンポーネントを構築する"""
        # グリッドレイアウトの設定
        self._root.columnconfigure(0, weight=1)
        self._root.rowconfigure(1, weight=1)

        # --- ヘッダーバー ---
        self._build_header()

        # --- メインコンテンツエリア ---
        self._build_main_content()

        # --- ステータスバー ---
        self._build_status_bar()

    def _build_header(self) -> None:
        """ヘッダーバーを構築する"""
        header = ttk.Frame(self._root, relief=tk.RIDGE, padding=5)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(2, weight=1)

        # アプリケーションタイトル
        title_label = ttk.Label(
            header,
            text="🔨 LocalForge",
            font=("", 13, "bold"),
        )
        title_label.grid(row=0, column=0, padx=(0, 20), sticky=tk.W)

        # モデルセレクター
        self._model_selector = ModelSelector(
            header,
            model_var=self._state.selected_model,
            on_model_change=self._on_model_changed,
            on_refresh=self._refresh_models,
            is_generating_var=self._state.is_generating,
        )
        self._model_selector.grid(row=0, column=1, padx=(0, 20), sticky=tk.W)

        # フォルダパス表示
        folder_label = ttk.Label(
            header,
            textvariable=self._state.folder_path,
            foreground="gray",
            font=("", 9),
        )
        folder_label.grid(row=0, column=2, sticky=tk.W)

        # フォルダ変更ボタン
        change_folder_btn = ttk.Button(
            header,
            text="📁 フォルダ変更",
            command=self._choose_folder,
        )
        change_folder_btn.grid(row=0, column=3, padx=(10, 0))

    def _build_main_content(self) -> None:
        """メインコンテンツエリアを構築する"""
        # メイン水平分割パネル
        main_paned = ttk.PanedWindow(self._root, orient=tk.HORIZONTAL)
        main_paned.grid(row=1, column=0, sticky="nsew")

        # --- 左パネル: ファイルツリー ---
        left_frame = ttk.Frame(main_paned, width=220)
        main_paned.add(left_frame, weight=0)
        left_frame.rowconfigure(0, weight=1)
        left_frame.columnconfigure(0, weight=1)

        self._folder_panel = FolderPanel(
            left_frame,
            on_regenerate=self._on_regenerate_file,
        )
        self._folder_panel.grid(row=0, column=0, sticky="nsew")

        # --- 中央パネル: メインワークスペース ---
        center_frame = ttk.Frame(main_paned)
        main_paned.add(center_frame, weight=3)
        center_frame.rowconfigure(0, weight=1)
        center_frame.columnconfigure(0, weight=1)

        # タブノートブック
        self._notebook = ttk.Notebook(center_frame)
        self._notebook.grid(row=0, column=0, sticky="nsew")

        # タブ1: プロンプト & プラン
        plan_tab = ttk.Frame(self._notebook)
        self._notebook.add(plan_tab, text="📝 プロンプト & プラン")
        plan_tab.rowconfigure(0, weight=1, minsize=120)
        plan_tab.rowconfigure(1, weight=3)
        plan_tab.columnconfigure(0, weight=1)

        self._prompt_panel = PromptPanel(
            plan_tab,
            on_generate_plan=self._on_generate_plan,
            on_clear=self._on_clear_prompt,
            is_generating_var=self._state.is_generating,
        )
        self._prompt_panel.grid(row=0, column=0, sticky="nsew", pady=(0, 5))

        self._plan_viewer = PlanViewer(
            plan_tab,
            on_approve=self._on_approve_plan,
            on_edit_resubmit=self._on_edit_resubmit_plan,
            on_reject=self._on_reject_plan,
        )
        self._plan_viewer.grid(row=1, column=0, sticky="nsew")

        # タブ2: 生成出力
        gen_tab = ttk.Frame(self._notebook)
        self._notebook.add(gen_tab, text="⚡ 生成出力")
        gen_tab.rowconfigure(0, weight=1)
        gen_tab.columnconfigure(0, weight=1)

        self._generation_panel = GenerationPanel(
            gen_tab,
            on_cancel=self._on_cancel_generation,
            progress_var=self._state.progress_value,
            progress_max_var=self._state.progress_max,
            progress_label_var=self._state.progress_label,
        )
        self._generation_panel.grid(row=0, column=0, sticky="nsew")

        # --- 右パネル: コンテキストビューア & Gitログ ---
        right_frame = ttk.Frame(main_paned, width=280)
        main_paned.add(right_frame, weight=1)
        right_frame.rowconfigure(0, weight=1)
        right_frame.columnconfigure(0, weight=1)

        self._context_viewer = ContextViewer(
            right_frame,
            on_git_init=self._on_git_init,
            on_git_commit_all=self._on_git_commit_all,
            on_view_diff=self._on_view_diff,
        )
        self._context_viewer.grid(row=0, column=0, sticky="nsew")
        self._context_viewer.set_on_refresh_context(self._refresh_context_view)

    def _build_status_bar(self) -> None:
        """ステータスバーを構築する"""
        status_frame = ttk.Frame(self._root, relief=tk.SUNKEN)
        status_frame.grid(row=2, column=0, sticky="ew")
        status_frame.columnconfigure(0, weight=1)

        # 左側のステータスメッセージ
        status_label = ttk.Label(
            status_frame,
            textvariable=self._state.status_text,
            anchor=tk.W,
            padding=(5, 2),
        )
        status_label.grid(row=0, column=0, sticky=tk.W)

        # 右側のgitブランチ表示
        git_label = ttk.Label(
            status_frame,
            textvariable=self._state.git_branch_text,
            anchor=tk.E,
            padding=(5, 2),
        )
        git_label.grid(row=0, column=1, sticky=tk.E)

    # ==================== 起動処理 ====================

    def _on_startup(self) -> None:
        """起動時の初期化処理（フォルダ選択を強制）"""
        # 前回のフォルダを自動ロードするか確認
        last_folder = self._prefs.last_opened_folder
        if last_folder and Path(last_folder).is_dir():
            result = messagebox.askyesno(
                "前回のプロジェクトを開く",
                f"前回のフォルダを開きますか？\n{last_folder}",
                parent=self._root,
            )
            if result:
                self._load_project(Path(last_folder))
                self._refresh_models()
                return

        # フォルダ選択ダイアログを表示（スキップ不可）
        self._choose_folder(skip_not_allowed=True)

    def _choose_folder(self, skip_not_allowed: bool = False) -> None:
        """
        フォルダ選択ダイアログを表示する。

        Args:
            skip_not_allowed: Trueの場合、選択をスキップできない
        """
        while True:
            folder_path = filedialog.askdirectory(
                title="プロジェクトフォルダを選択してください",
                parent=self._root,
            )

            if folder_path:
                self._load_project(Path(folder_path))
                self._refresh_models()
                break
            elif not skip_not_allowed:
                # スキップ可能な場合は終了
                break
            else:
                # スキップ不可の場合は再度確認
                result = messagebox.askretrycancel(
                    "フォルダが必要です",
                    "LocalForgeを使用するにはフォルダを選択する必要があります。\n"
                    "フォルダを選択しないと終了します。",
                    parent=self._root,
                )
                if not result:
                    self._root.quit()
                    return

    def _load_project(self, root_path: Path) -> None:
        """
        プロジェクトをロードし、UIを更新する。

        Args:
            root_path: プロジェクトのルートパス
        """
        try:
            project = self._project_svc.load_or_create_project(root_path)
            self._state.project = project

            # UIを更新
            self._state.folder_path.set(str(root_path))
            branch = self._project_svc.get_current_branch(project)
            self._state.set_git_branch(branch)
            self._state.set_status(f"プロジェクトを読み込みました: {root_path.name}")

            # 前回のモデルを復元
            if project.config.selected_model:
                self._state.selected_model.set(project.config.selected_model)

            # ファイルツリーを更新
            self._refresh_file_tree()

            # コンテキストビューアを更新
            self._refresh_context_view()

            # Gitログを更新
            self._refresh_git_log()

            # グローバル設定を保存
            self._prefs.last_opened_folder = str(root_path)
            self._save_preferences()

            logger.info(f"プロジェクトをロードしました: {root_path}")

        except Exception as e:
            logger.error(f"プロジェクトのロードに失敗しました: {e}")
            messagebox.showerror(
                "エラー",
                f"プロジェクトのロードに失敗しました:\n{e}",
                parent=self._root,
            )

    # ==================== モデル管理 ====================

    def _refresh_models(self) -> None:
        """Ollamaのモデル一覧を非同期で更新する"""
        if self._state.is_loading_models.get():
            return

        self._state.is_loading_models.set(True)
        self._model_selector.set_loading(True)
        self._state.set_status("Ollamaモデルを取得中...")

        def _fetch_models():
            try:
                models = self._ollama.list_models()
                self._root.after(0, lambda: self._on_models_loaded(models))
            except OllamaConnectionError as e:
                self._root.after(0, lambda: self._on_models_load_error(e))
            except Exception as e:
                self._root.after(0, lambda: self._on_models_load_error(e))

        threading.Thread(target=_fetch_models, daemon=True, name="ModelFetchThread").start()

    def _on_models_loaded(self, models: list[str]) -> None:
        """
        モデル一覧の取得完了時の処理。

        Args:
            models: 取得したモデル名のリスト
        """
        self._state.is_loading_models.set(False)
        self._model_selector.set_loading(False)

        if models:
            self._model_selector.set_models(models)
            self._state.set_status(f"{len(models)}個のモデルを読み込みました")
        else:
            self._state.set_status("利用可能なモデルがありません。Ollamaでモデルをpullしてください")

    def _on_models_load_error(self, error: Exception) -> None:
        """
        モデル一覧の取得失敗時の処理。

        Args:
            error: 発生したエラー
        """
        self._state.is_loading_models.set(False)
        self._model_selector.set_loading(False)
        self._state.set_status("Ollamaに接続できません")

        messagebox.showerror(
            "Ollama接続エラー",
            "Ollamaサーバーに接続できません。\n\n"
            "以下を確認してください:\n"
            "1. Ollamaがインストールされているか確認してください\n"
            "2. ターミナルで 'ollama serve' を実行してください\n"
            "3. http://localhost:11434 にアクセスできるか確認してください",
            parent=self._root,
        )

    def _on_model_changed(self, model: str) -> None:
        """
        モデルが変更された時の処理。

        Args:
            model: 選択されたモデル名
        """
        if self._state.project:
            self._project_svc.update_model(self._state.project, model)
            self._state.set_status(f"モデルを変更しました: {model}")
            logger.info(f"モデルを変更しました: {model}")

    # ==================== プラン生成 ====================

    def _on_generate_plan(self, prompt: str) -> None:
        """
        プラン生成ボタンがクリックされた時の処理。

        Args:
            prompt: ユーザーのプロンプトテキスト
        """
        if not self._validate_ready_to_generate():
            return

        project = self._state.project
        model = self._state.selected_model.get()

        # 生成状態に遷移
        self._state.set_generating(True)
        self._generation_panel.set_cancel_enabled(True)
        self._generation_panel.clear_output()
        self._generation_panel.show_info(f"プランを生成中... (モデル: {model})")

        # 生成出力タブに切り替え
        self._notebook.select(1)

        # キューポーリングを開始
        self._start_queue_polling()

        # 非同期でプラン生成を実行
        self._generation_svc.generate_plan_async(
            project=project,
            model=model,
            user_prompt=prompt,
            ui_queue=self._ui_queue,
        )

        logger.info("プラン生成を開始しました")

    def _on_approve_plan(self, plan: GenerationPlan) -> None:
        """
        プランが承認された時の処理。

        Args:
            plan: 承認されたGenerationPlan
        """
        if not self._validate_ready_to_generate():
            return

        self._state.current_plan = plan
        project = self._state.project
        model = self._state.selected_model.get()

        # 確認ダイアログ
        result = messagebox.askokcancel(
            "プランの承認",
            f"以下のプランでファイルを生成します:\n\n"
            f"プロジェクト: {plan.project_name}\n"
            f"ファイル数: {len(plan.files)}\n\n"
            f"よろしいですか？",
            parent=self._root,
        )
        if not result:
            return

        # 生成状態に遷移
        self._state.set_generating(True)
        self._generation_panel.set_cancel_enabled(True)
        self._generation_panel.clear_output()
        self._generation_panel.reset_progress()
        self._state.update_progress(0, len(plan.generation_order))

        # 生成出力タブに切り替え
        self._notebook.select(1)

        # キューポーリングを開始
        self._start_queue_polling()

        # 非同期でファイル生成を実行
        self._generation_svc.generate_files_async(
            project=project,
            model=model,
            plan=plan,
            ui_queue=self._ui_queue,
        )

        logger.info(f"ファイル生成を開始しました: {len(plan.files)}ファイル")

    def _on_edit_resubmit_plan(self, json_content: str) -> None:
        """
        プランが編集・再提出された時の処理。

        Args:
            json_content: 編集されたJSONコンテンツ
        """
        try:
            # JSONをパースしてプランを再構築
            plan = self._generation_svc._parse_plan_json(json_content)
            self._plan_viewer.show_plan(plan)
            self._state.set_status("プランを更新しました")
        except PlanParseError as e:
            messagebox.showerror(
                "JSONパースエラー",
                f"プランのJSONが不正です:\n{e}",
                parent=self._root,
            )

    def _on_reject_plan(self) -> None:
        """プランが却下された時の処理"""
        self._state.current_plan = None
        self._state.set_status("プランを却下しました。新しいプロンプトを入力してください")
        # プロンプト & プランタブに切り替え
        self._notebook.select(0)
        logger.info("プランを却下しました")

    def _on_clear_prompt(self) -> None:
        """プロンプトがクリアされた時の処理"""
        self._plan_viewer.clear()
        self._state.set_status("クリアしました")

    # ==================== ファイル再生成 ====================

    def _on_regenerate_file(self, file_path: str) -> None:
        """
        ファイル再生成が要求された時の処理。

        Args:
            file_path: 再生成するファイルのパス
        """
        if not self._validate_ready_to_generate():
            return

        self._show_regeneration_dialog(file_path)

    def _show_regeneration_dialog(self, file_path: str) -> None:
        """
        ファイル再生成ダイアログを表示する。

        Args:
            file_path: 再生成するファイルのパス
        """
        project = self._state.project
        dialog = tk.Toplevel(self._root)
        dialog.title(f"再生成: {file_path}")
        dialog.geometry("700x500")
        dialog.resizable(True, True)
        dialog.transient(self._root)
        dialog.grab_set()

        # 現在のファイル内容を表示
        current_frame = ttk.LabelFrame(dialog, text=f"現在のファイル内容: {file_path}")
        current_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 5))

        current_text = scrolledtext.ScrolledText(
            current_frame,
            wrap=tk.NONE,
            font=("Courier", 10),
            state=tk.DISABLED,
            height=10,
        )
        current_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # 現在のファイル内容を読み込む
        full_path = project.root_path / file_path
        try:
            if full_path.exists():
                content = self._fs.read_file(full_path)
                current_text.configure(state=tk.NORMAL)
                current_text.insert("1.0", content)
                current_text.configure(state=tk.DISABLED)
        except Exception:
            pass

        # 追加指示の入力
        instruction_frame = ttk.LabelFrame(dialog, text="追加の指示")
        instruction_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 5))

        instruction_text = tk.Text(
            instruction_frame,
            wrap=tk.WORD,
            font=("", 11),
            height=5,
        )
        instruction_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        instruction_text.insert("1.0", "例: エラーハンドリングを追加してください")

        # ボタンエリア
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(fill=tk.X, padx=10, pady=(0, 10))

        def _do_regenerate():
            instructions = instruction_text.get("1.0", tk.END).strip()
            if not instructions or instructions == "例: エラーハンドリングを追加してください":
                messagebox.showwarning("入力エラー", "追加の指示を入力してください", parent=dialog)
                return

            dialog.destroy()
            self._start_regeneration(file_path, instructions)

        regenerate_btn = ttk.Button(btn_frame, text="🔄 再生成", command=_do_regenerate)
        regenerate_btn.pack(side=tk.LEFT, padx=5)

        cancel_btn = ttk.Button(btn_frame, text="キャンセル", command=dialog.destroy)
        cancel_btn.pack(side=tk.LEFT)

    def _start_regeneration(self, file_path: str, instructions: str) -> None:
        """
        ファイル再生成を開始する。

        Args:
            file_path: 再生成するファイルのパス
            instructions: 追加の指示
        """
        project = self._state.project
        model = self._state.selected_model.get()

        # 生成状態に遷移
        self._state.set_generating(True)
        self._generation_panel.set_cancel_enabled(True)
        self._generation_panel.clear_output()
        self._generation_panel.show_info(f"再生成中: {file_path}")

        # 生成出力タブに切り替え
        self._notebook.select(1)

        # キューポーリングを開始
        self._start_queue_polling()

        # 非同期で再生成を実行
        self._generation_svc.regenerate_file_async(
            project=project,
            model=model,
            file_path=file_path,
            additional_instructions=instructions,
            ui_queue=self._ui_queue,
        )

    # ==================== キューポーリング ====================

    def _start_queue_polling(self) -> None:
        """UIキューのポーリングを開始する"""
        self._root.after(QUEUE_POLL_INTERVAL_MS, self._poll_ui_queue)

    def _poll_ui_queue(self) -> None:
        """
        UIキューからイベントを取得してUIを更新する。

        このメソッドはTkinterのafter()で定期的に呼び出される。
        """
        try:
            while True:
                event: GenerationEvent = self._ui_queue.get_nowait()
                self._handle_generation_event(event)
        except queue.Empty:
            pass

        # 生成中の場合はポーリングを継続
        if self._state.is_generating.get():
            self._root.after(QUEUE_POLL_INTERVAL_MS, self._poll_ui_queue)

    def _handle_generation_event(self, event: GenerationEvent) -> None:
        """
        生成イベントを処理してUIを更新する。

        Args:
            event: 処理するGenerationEvent
        """
        if event.event_type == EVENT_CHUNK:
            # ストリーミングチャンクをテキストウィジェットに追加
            self._generation_panel.append_chunk(str(event.data))

        elif event.event_type == EVENT_FILE_START:
            # ファイル生成開始
            self._generation_panel.start_file_generation(str(event.data))

        elif event.event_type == EVENT_FILE_DONE:
            # ファイル生成完了
            data = event.data
            if isinstance(data, dict):
                self._generation_panel.show_file_complete(data.get("path", ""))
                self._refresh_file_tree()
                self._refresh_git_log()

        elif event.event_type == EVENT_PLAN_DONE:
            # プラン生成完了
            plan: GenerationPlan = event.data
            self._state.current_plan = plan
            self._plan_viewer.show_plan(plan)
            self._state.set_generating(False)
            self._generation_panel.set_cancel_enabled(False)
            # プロンプト & プランタブに切り替え
            self._notebook.select(0)

        elif event.event_type == EVENT_PROGRESS:
            # 進捗更新
            if isinstance(event.data, tuple):
                current, total = event.data
                self._state.update_progress(current, total)

        elif event.event_type == EVENT_STATUS:
            # ステータスメッセージ更新
            self._state.set_status(str(event.data))

        elif event.event_type == EVENT_ERROR:
            # エラー処理
            error = event.data
            if isinstance(error, Exception):
                self._generation_panel.show_error(str(error))
                messagebox.showerror(
                    "エラー",
                    str(error),
                    parent=self._root,
                )
            self._state.set_generating(False)
            self._generation_panel.set_cancel_enabled(False)

        elif event.event_type == EVENT_ALL_DONE:
            # 全生成完了
            data = event.data
            if isinstance(data, dict):
                completed = data.get("completed", 0)
                total = data.get("total", 0)
                self._generation_panel.show_all_complete(completed, total)
                self._state.update_progress(completed, total)
            self._state.set_generating(False)
            self._generation_panel.set_cancel_enabled(False)
            self._refresh_file_tree()
            self._refresh_context_view()
            self._refresh_git_log()

    # ==================== Git操作 ====================

    def _on_git_init(self) -> None:
        """Git Initボタンがクリックされた時の処理"""
        if not self._state.project:
            return

        try:
            self._project_svc.git_init(self._state.project)
            branch = self._project_svc.get_current_branch(self._state.project)
            self._state.set_git_branch(branch)
            self._state.set_status("gitリポジトリを初期化しました")
            messagebox.showinfo("Git Init", "gitリポジトリを初期化しました", parent=self._root)
        except Exception as e:
            messagebox.showerror("Git Initエラー", str(e), parent=self._root)

    def _on_git_commit_all(self) -> None:
        """Commit Allボタンがクリックされた時の処理"""
        if not self._state.project:
            return

        try:
            commit_hash = self._project_svc.git_commit_all(self._state.project)
            self._state.set_status(f"コミットしました: {commit_hash}")
            self._refresh_git_log()
        except Exception as e:
            messagebox.showerror("コミットエラー", str(e), parent=self._root)

    def _on_view_diff(self) -> None:
        """View Diffボタンがクリックされた時の処理"""
        if not self._state.project:
            return

        diff_content = self._project_svc.get_git_diff(self._state.project)
        show_diff_dialog(self._root, diff_content)

    def _on_cancel_generation(self) -> None:
        """生成キャンセルボタンがクリックされた時の処理"""
        self._generation_svc.cancel()
        self._state.set_generating(False)
        self._generation_panel.set_cancel_enabled(False)
        self._state.set_status("生成をキャンセルしました")

    # ==================== UI更新 ====================

    def _refresh_file_tree(self) -> None:
        """ファイルツリーを更新する"""
        if not self._state.project:
            return

        try:
            file_node = self._fs.build_file_tree(self._state.project.root_path)
            self._folder_panel.refresh(file_node)
        except Exception as e:
            logger.warning(f"ファイルツリーの更新に失敗しました: {e}")

    def _refresh_context_view(self) -> None:
        """コンテキストビューアを更新する"""
        if not self._state.project:
            return

        try:
            context_path = self._state.project.context_path
            if context_path.exists():
                content = self._fs.read_file(context_path)
                self._context_viewer.update_context(content)
            else:
                self._context_viewer.update_context("（コンテキストがまだ作成されていません）")
        except Exception as e:
            logger.warning(f"コンテキストビューアの更新に失敗しました: {e}")

    def _refresh_git_log(self) -> None:
        """Gitログを更新する"""
        if not self._state.project:
            return

        try:
            commits = self._project_svc.get_git_log(self._state.project, max_count=20)
            self._context_viewer.update_git_log(commits)

            branch = self._project_svc.get_current_branch(self._state.project)
            self._state.set_git_branch(branch)
        except Exception as e:
            logger.warning(f"Gitログの更新に失敗しました: {e}")

    # ==================== バリデーション ====================

    def _validate_ready_to_generate(self) -> bool:
        """
        生成を開始できる状態かどうかを確認する。

        Returns:
            生成可能な場合はTrue、そうでない場合はFalse
        """
        if not self._state.project:
            messagebox.showwarning("プロジェクトなし", "フォルダを選択してください", parent=self._root)
            return False

        if self._state.is_generating.get():
            messagebox.showwarning("生成中", "現在ファイルを生成中です。完了またはキャンセルしてください", parent=self._root)
            return False

        model = self._state.selected_model.get()
        if not model:
            messagebox.showwarning("モデル未選択", "Ollamaモデルを選択してください", parent=self._root)
            return False

        return True

    # ==================== 設定の保存/復元 ====================

    def _load_preferences(self) -> GlobalPreferences:
        """
        グローバル設定をファイルから読み込む。

        Returns:
            GlobalPreferencesオブジェクト
        """
        try:
            if PREFS_PATH.exists():
                content = PREFS_PATH.read_text(encoding="utf-8")
                data = json.loads(content)
                return GlobalPreferences(**data)
        except Exception as e:
            logger.warning(f"設定のロードに失敗しました: {e}")
        return GlobalPreferences()

    def _save_preferences(self) -> None:
        """グローバル設定をファイルに保存する"""
        try:
            # ウィンドウの位置とサイズを取得
            self._prefs.window_geometry = self._root.geometry()
            PREFS_PATH.write_text(self._prefs.to_json(), encoding="utf-8")
        except Exception as e:
            logger.warning(f"設定の保存に失敗しました: {e}")

    def _restore_window_geometry(self) -> None:
        """ウィンドウのジオメトリを復元する"""
        try:
            if self._prefs.window_geometry:
                self._root.geometry(self._prefs.window_geometry)
        except Exception:
            # デフォルトジオメトリを使用
            self._root.geometry("1200x750")

    def _on_close(self) -> None:
        """ウィンドウが閉じられる時の処理"""
        # 生成中の場合は確認
        if self._state.is_generating.get():
            result = messagebox.askokcancel(
                "終了の確認",
                "現在ファイルを生成中です。\n終了してもよいですか？",
                parent=self._root,
            )
            if not result:
                return
            self._generation_svc.cancel()

        # 設定を保存
        self._save_preferences()

        # Ollamaクライアントを閉じる
        self._ollama.close()

        self._root.quit()
        self._root.destroy()
