"""
ファイル生成サービス

LLMによるファイル生成のオーケストレーションを担当するサービス。
プラン生成・ファイル生成・コミット・コンテキスト更新の全工程を管理する。
"""

from __future__ import annotations

import json
import logging
import queue
import re
import threading
import time
import traceback
from pathlib import Path
from typing import Callable

from localforge.application.context_service import ContextService
from localforge.domain.exceptions import (
    GitOperationError,
    LocalForgeError,
    PlanParseError,
)
from localforge.domain.models import (
    GenerationLogEntry,
    GenerationPlan,
    GenerationStatus,
    PlanFile,
    Project,
)
from localforge.domain.ports import FileSystemPort, GitPort, LLMPort

# ロガーの設定
logger = logging.getLogger(__name__)

# キューに送るイベントの種別定数
EVENT_CHUNK = "chunk"          # テキストチャンク
EVENT_FILE_START = "file_start"    # ファイル生成開始
EVENT_FILE_DONE = "file_done"     # ファイル生成完了
EVENT_PLAN_DONE = "plan_done"     # プラン生成完了
EVENT_ERROR = "error"         # エラー発生
EVENT_STATUS = "status"        # ステータスメッセージ更新
EVENT_PROGRESS = "progress"      # 進捗更新
EVENT_ALL_DONE = "all_done"      # 全生成完了


class GenerationEvent:
    """UIスレッドへ送るイベントを表すデータクラス"""

    __slots__ = ("event_type", "data")

    def __init__(self, event_type: str, data: object = None) -> None:
        """
        GenerationEventを初期化する。

        Args:
            event_type: イベントの種別
            data: イベントに付随するデータ
        """
        self.event_type = event_type
        self.data = data


class GenerationService:
    """
    ファイル生成オーケストレーターサービスクラス。

    LLMを使用したプラン生成とファイル生成の全工程を管理する。
    すべてのLLMコールはワーカースレッドで実行し、UIスレッドとはqueueで通信する。
    """

    def __init__(
        self,
        llm_port: LLMPort,
        filesystem_port: FileSystemPort,
        git_port: GitPort,
        context_service: ContextService,
    ) -> None:
        """
        GenerationServiceを初期化する。

        Args:
            llm_port: LLMバックエンドのポート
            filesystem_port: ファイルシステムのポート
            git_port: gitのポート
            context_service: コンテキスト管理サービス
        """
        self._llm = llm_port
        self._fs = filesystem_port
        self._git = git_port
        self._context = context_service

        # スレッド制御フラグ
        self._cancel_flag = threading.Event()
        self._worker_thread: threading.Thread | None = None

        logger.info("GenerationServiceを初期化しました")

    def is_running(self) -> bool:
        """生成処理が実行中かどうかを返す"""
        return self._worker_thread is not None and self._worker_thread.is_alive()

    def cancel(self) -> None:
        """実行中の生成処理をキャンセルする"""
        self._cancel_flag.set()
        logger.info("生成処理のキャンセルを要求しました")

    def generate_plan_async(
        self,
        project: Project,
        model: str,
        user_prompt: str,
        ui_queue: queue.Queue,
    ) -> threading.Thread:
        """
        プラン生成を非同期（別スレッド）で実行する。

        Args:
            project: プロジェクトオブジェクト
            model: 使用するOllamaモデル名
            user_prompt: ユーザーの入力プロンプト
            ui_queue: UIスレッドとの通信キュー

        Returns:
            開始したワーカースレッド
        """
        self._cancel_flag.clear()

        thread = threading.Thread(
            target=self._plan_worker,
            args=(project, model, user_prompt, ui_queue),
            daemon=True,
            name="PlanGenerationWorker",
        )
        self._worker_thread = thread
        thread.start()
        logger.info("プラン生成スレッドを開始しました")
        return thread

    def generate_files_async(
        self,
        project: Project,
        model: str,
        plan: GenerationPlan,
        ui_queue: queue.Queue,
    ) -> threading.Thread:
        """
        ファイル生成を非同期（別スレッド）で実行する。

        Args:
            project: プロジェクトオブジェクト
            model: 使用するOllamaモデル名
            plan: 生成プラン
            ui_queue: UIスレッドとの通信キュー

        Returns:
            開始したワーカースレッド
        """
        self._cancel_flag.clear()

        thread = threading.Thread(
            target=self._generation_worker,
            args=(project, model, plan, ui_queue),
            daemon=True,
            name="FileGenerationWorker",
        )
        self._worker_thread = thread
        thread.start()
        logger.info("ファイル生成スレッドを開始しました")
        return thread

    def regenerate_file_async(
        self,
        project: Project,
        model: str,
        file_path: str,
        additional_instructions: str,
        ui_queue: queue.Queue,
    ) -> threading.Thread:
        """
        ファイル再生成を非同期（別スレッド）で実行する。

        Args:
            project: プロジェクトオブジェクト
            model: 使用するOllamaモデル名
            file_path: 再生成するファイルのパス
            additional_instructions: 追加の指示
            ui_queue: UIスレッドとの通信キュー

        Returns:
            開始したワーカースレッド
        """
        self._cancel_flag.clear()

        thread = threading.Thread(
            target=self._regeneration_worker,
            args=(project, model, file_path, additional_instructions, ui_queue),
            daemon=True,
            name="RegenerationWorker",
        )
        self._worker_thread = thread
        thread.start()
        logger.info(f"ファイル再生成スレッドを開始しました: {file_path}")
        return thread

    def _plan_worker(
        self,
        project: Project,
        model: str,
        user_prompt: str,
        ui_queue: queue.Queue,
    ) -> None:
        """
        プラン生成ワーカー（別スレッドで実行）。

        Args:
            project: プロジェクトオブジェクト
            model: 使用するOllamaモデル名
            user_prompt: ユーザーの入力プロンプト
            ui_queue: UIスレッドとの通信キュー
        """
        start_time = time.time()
        raw_content = []

        try:
            ui_queue.put(GenerationEvent(EVENT_STATUS, "プランを生成中..."))

            # プロンプトを構築
            system_prompt, full_user_prompt = self._context.build_plan_prompt(project, user_prompt)

            # ストリーミングで生成
            for chunk in self._llm.stream_completion(
                prompt=full_user_prompt,
                model=model,
                system_prompt=system_prompt,
                temperature=0.7,
            ):
                if self._cancel_flag.is_set():
                    ui_queue.put(GenerationEvent(EVENT_STATUS, "キャンセルされました"))
                    return

                raw_content.append(chunk)
                ui_queue.put(GenerationEvent(EVENT_CHUNK, chunk))

            # 生成されたJSONをパース
            full_content = "".join(raw_content)
            plan = self._parse_plan_json(full_content)

            # 生成ログを記録
            elapsed = time.time() - start_time
            self._log_entry(project, GenerationLogEntry(
                event_type="plan_generation",
                model=model,
                response_time_seconds=elapsed,
                prompt_tokens_estimate=len(full_user_prompt) // 4,
                success=True,
                metadata={"project_name": plan.project_name},
            ))

            ui_queue.put(GenerationEvent(EVENT_PLAN_DONE, plan))
            ui_queue.put(GenerationEvent(EVENT_STATUS, f"プランを生成しました: {plan.project_name}"))

        except PlanParseError as e:
            elapsed = time.time() - start_time
            self._log_entry(project, GenerationLogEntry(
                event_type="plan_generation",
                model=model,
                response_time_seconds=elapsed,
                success=False,
                error_message=str(e),
            ))
            ui_queue.put(GenerationEvent(EVENT_ERROR, e))
            ui_queue.put(GenerationEvent(EVENT_STATUS, "プランの生成に失敗しました"))

        except Exception as e:
            elapsed = time.time() - start_time
            tb = traceback.format_exc()
            self._log_entry(project, GenerationLogEntry(
                event_type="plan_generation",
                model=model,
                response_time_seconds=elapsed,
                success=False,
                error_message=str(e),
                traceback=tb,
            ))
            ui_queue.put(GenerationEvent(EVENT_ERROR, LocalForgeError(str(e), tb)))
            ui_queue.put(GenerationEvent(EVENT_STATUS, "エラーが発生しました"))

    def _generation_worker(
        self,
        project: Project,
        model: str,
        plan: GenerationPlan,
        ui_queue: queue.Queue,
    ) -> None:
        """
        ファイル生成ワーカー（別スレッドで実行）。

        Args:
            project: プロジェクトオブジェクト
            model: 使用するOllamaモデル名
            plan: 生成プラン
            ui_queue: UIスレッドとの通信キュー
        """
        # 初期コンテキストを設定
        self._context.initialize_context(project, plan)

        # 生成済みファイルの辞書（パス→内容）
        generated_files: dict[str, str] = {}

        total_files = len(plan.generation_order)
        completed_files = 0

        for file_path in plan.generation_order:
            # キャンセルチェック
            if self._cancel_flag.is_set():
                ui_queue.put(GenerationEvent(EVENT_STATUS, "生成がキャンセルされました"))
                return

            plan_file = plan.get_file_by_path(file_path)
            if plan_file is None:
                logger.warning(f"generation_orderに未定義のファイルが含まれています: {file_path}")
                continue

            # ファイル生成開始イベント
            plan_file.status = GenerationStatus.IN_PROGRESS
            ui_queue.put(GenerationEvent(EVENT_FILE_START, file_path))
            ui_queue.put(GenerationEvent(
                EVENT_STATUS,
                f"生成中: {file_path}... (進捗: {completed_files}/{total_files})",
            ))

            start_time = time.time()
            generated_content_chunks: list[str] = []

            try:
                # 生成プロンプトを構築
                system_prompt, user_prompt = self._context.build_generation_prompt(
                    project, plan, plan_file, generated_files
                )

                # ストリーミングで生成
                token_count = 0
                for chunk in self._llm.stream_completion(
                    prompt=user_prompt,
                    model=model,
                    system_prompt=system_prompt,
                    temperature=0.3,
                ):
                    if self._cancel_flag.is_set():
                        ui_queue.put(GenerationEvent(EVENT_STATUS, "生成がキャンセルされました"))
                        return

                    generated_content_chunks.append(chunk)
                    token_count += 1
                    ui_queue.put(GenerationEvent(EVENT_CHUNK, chunk))

                    # トークン数をステータスバーに定期更新
                    if token_count % 50 == 0:
                        ui_queue.put(GenerationEvent(
                            EVENT_STATUS,
                            f"生成中: {file_path}... (トークン: {token_count})",
                        ))

                # 生成されたコンテンツを結合
                generated_content = "".join(generated_content_chunks)

                # ファイルをディスクに書き込む
                full_path = project.root_path / file_path
                self._fs.write_file(full_path, generated_content)
                logger.info(f"ファイルを書き込みました: {file_path}")

                # gitにコミット
                try:
                    self._git.add(project.root_path, full_path)
                    self._git.commit(
                        project.root_path,
                        f"feat: generate {file_path}",
                    )
                    logger.info(f"コミットしました: feat: generate {file_path}")
                except GitOperationError as e:
                    logger.warning(f"コミットに失敗しました: {e}")

                # コンテキストを更新
                try:
                    self._context.update_context(
                        project, model, file_path, plan_file.description, generated_content
                    )
                except Exception as e:
                    logger.warning(f"コンテキストの更新に失敗しました: {e}")

                # 生成済みファイルとして記録
                generated_files[file_path] = generated_content
                plan_file.status = GenerationStatus.COMPLETED
                plan_file.generated_content = generated_content
                completed_files += 1

                # 生成ログを記録
                elapsed = time.time() - start_time
                self._log_entry(project, GenerationLogEntry(
                    event_type="file_generation",
                    model=model,
                    file_path=file_path,
                    response_time_seconds=elapsed,
                    prompt_tokens_estimate=len(user_prompt) // 4,
                    success=True,
                ))

                # ファイル生成完了イベント
                ui_queue.put(GenerationEvent(EVENT_FILE_DONE, {
                    "path": file_path,
                    "completed": completed_files,
                    "total": total_files,
                }))
                ui_queue.put(GenerationEvent(EVENT_PROGRESS, (completed_files, total_files)))

            except Exception as e:
                elapsed = time.time() - start_time
                tb = traceback.format_exc()
                plan_file.status = GenerationStatus.FAILED

                self._log_entry(project, GenerationLogEntry(
                    event_type="file_generation",
                    model=model,
                    file_path=file_path,
                    response_time_seconds=elapsed,
                    success=False,
                    error_message=str(e),
                    traceback=tb,
                ))

                error = LocalForgeError(f"{file_path}の生成に失敗しました: {e}", tb)
                ui_queue.put(GenerationEvent(EVENT_ERROR, error))
                logger.error(f"ファイル生成エラー ({file_path}): {e}")

                # エラーが発生しても次のファイルの生成を試みる
                completed_files += 1

        # 全生成完了
        ui_queue.put(GenerationEvent(EVENT_ALL_DONE, {
            "completed": completed_files,
            "total": total_files,
        }))
        ui_queue.put(GenerationEvent(EVENT_STATUS, f"生成完了: {completed_files}/{total_files} ファイル"))
        logger.info(f"全ファイル生成完了: {completed_files}/{total_files}")

    def _regeneration_worker(
        self,
        project: Project,
        model: str,
        file_path: str,
        additional_instructions: str,
        ui_queue: queue.Queue,
    ) -> None:
        """
        ファイル再生成ワーカー（別スレッドで実行）。

        Args:
            project: プロジェクトオブジェクト
            model: 使用するOllamaモデル名
            file_path: 再生成するファイルのパス
            additional_instructions: 追加の指示
            ui_queue: UIスレッドとの通信キュー
        """
        start_time = time.time()
        generated_content_chunks: list[str] = []

        try:
            ui_queue.put(GenerationEvent(EVENT_STATUS, f"再生成中: {file_path}..."))

            # 現在のファイル内容を読み込む
            full_path = project.root_path / file_path
            if self._fs.exists(full_path):
                current_content = self._fs.read_file(full_path)
            else:
                current_content = ""

            # 再生成プロンプトを構築
            system_prompt, user_prompt = self._context.build_regeneration_prompt(
                project, file_path, current_content, additional_instructions
            )

            # ストリーミングで生成
            token_count = 0
            for chunk in self._llm.stream_completion(
                prompt=user_prompt,
                model=model,
                system_prompt=system_prompt,
                temperature=0.5,
            ):
                if self._cancel_flag.is_set():
                    ui_queue.put(GenerationEvent(EVENT_STATUS, "再生成がキャンセルされました"))
                    return

                generated_content_chunks.append(chunk)
                token_count += 1
                ui_queue.put(GenerationEvent(EVENT_CHUNK, chunk))

            # 生成されたコンテンツを結合
            generated_content = "".join(generated_content_chunks)

            # ファイルをディスクに書き込む
            self._fs.write_file(full_path, generated_content)

            # gitにコミット
            try:
                self._git.add(project.root_path, full_path)
                self._git.commit(
                    project.root_path,
                    f"refactor: regenerate {file_path}",
                )
            except GitOperationError as e:
                logger.warning(f"再生成後のコミットに失敗しました: {e}")

            # コンテキストを更新
            try:
                self._context.update_context(
                    project, model, file_path, "再生成されたファイル", generated_content
                )
            except Exception as e:
                logger.warning(f"コンテキストの更新に失敗しました: {e}")

            elapsed = time.time() - start_time
            self._log_entry(project, GenerationLogEntry(
                event_type="file_regeneration",
                model=model,
                file_path=file_path,
                response_time_seconds=elapsed,
                prompt_tokens_estimate=len(user_prompt) // 4,
                success=True,
            ))

            ui_queue.put(GenerationEvent(EVENT_FILE_DONE, {
                "path": file_path,
                "completed": 1,
                "total": 1,
            }))
            ui_queue.put(GenerationEvent(EVENT_ALL_DONE, {"completed": 1, "total": 1}))
            ui_queue.put(GenerationEvent(EVENT_STATUS, f"再生成完了: {file_path}"))

        except Exception as e:
            elapsed = time.time() - start_time
            tb = traceback.format_exc()

            self._log_entry(project, GenerationLogEntry(
                event_type="file_regeneration",
                model=model,
                file_path=file_path,
                response_time_seconds=elapsed,
                success=False,
                error_message=str(e),
                traceback=tb,
            ))

            error = LocalForgeError(f"再生成に失敗しました: {e}", tb)
            ui_queue.put(GenerationEvent(EVENT_ERROR, error))
            ui_queue.put(GenerationEvent(EVENT_STATUS, f"再生成に失敗しました: {file_path}"))

    def _parse_plan_json(self, raw_content: str) -> GenerationPlan:
        """
        LLMのレスポンスからJSONプランをパースする。

        マークダウンコードブロックやテキスト前後の不要な部分を除去してパースする。

        Args:
            raw_content: LLMの生のレスポンス

        Returns:
            GenerationPlanオブジェクト

        Raises:
            PlanParseError: JSONのパースに失敗した場合
        """
        # コードブロックのマークダウンを除去
        content = raw_content.strip()

        # ```json ... ``` または ``` ... ``` ブロックを検索
        code_block_pattern = r"```(?:json)?\s*([\s\S]*?)\s*```"
        match = re.search(code_block_pattern, content)
        if match:
            content = match.group(1).strip()

        # JSONオブジェクトの開始位置を見つける
        start_idx = content.find("{")
        end_idx = content.rfind("}")

        if start_idx == -1 or end_idx == -1:
            raise PlanParseError(raw_content, "JSONオブジェクトが見つかりません")

        json_str = content[start_idx:end_idx + 1]

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            raise PlanParseError(raw_content, f"JSONパースエラー: {e}") from e

        try:
            # PlanFileのリストを作成
            files = []
            for f in data.get("files", []):
                files.append(PlanFile(
                    path=f["path"],
                    description=f.get("description", ""),
                    dependencies=f.get("dependencies", []),
                ))

            plan = GenerationPlan(
                project_name=data.get("project_name", "Unknown Project"),
                description=data.get("description", ""),
                tech_stack=data.get("tech_stack", []),
                files=files,
                generation_order=data.get("generation_order", [f.path for f in files]),
            )
            return plan

        except Exception as e:
            raise PlanParseError(raw_content, f"プランの構造が不正です: {e}") from e

    def _log_entry(self, project: Project, entry: GenerationLogEntry) -> None:
        """
        生成ログエントリを記録する。

        Args:
            project: プロジェクトオブジェクト
            entry: 記録するログエントリ
        """
        try:
            self._fs.append_file(project.generation_log_path, entry.to_jsonl())
        except Exception as e:
            logger.warning(f"ログの書き込みに失敗しました: {e}")
