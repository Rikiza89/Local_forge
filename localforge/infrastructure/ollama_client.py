"""
OllamaのHTTP APIラッパー

Ollamaローカルサーバーとの通信を担当するインフラストラクチャアダプター。
ストリーミングとノンストリーミングの両方のAPIコールをサポートする。
"""

from __future__ import annotations

import json
import logging
from typing import Generator

import requests
from requests.exceptions import ConnectionError, RequestException, Timeout

from localforge.domain.exceptions import (
    OllamaConnectionError,
    OllamaModelNotFoundError,
)

# ロガーの設定
logger = logging.getLogger(__name__)

# OllamaのデフォルトAPIエンドポイント
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"

# HTTPタイムアウト設定（秒）
CONNECT_TIMEOUT = 5
READ_TIMEOUT = 120


class OllamaClient:
    """
    OllamaのHTTP APIラッパークラス。

    Ollamaサーバーへの接続、モデル一覧取得、
    テキスト生成（ストリーミング/非ストリーミング）を提供する。
    """

    def __init__(self, base_url: str = DEFAULT_OLLAMA_BASE_URL) -> None:
        """
        OllamaClientを初期化する。

        Args:
            base_url: OllamaサーバーのベースURL
        """
        # ベースURLの末尾スラッシュを除去
        self._base_url = base_url.rstrip("/")
        self._session = requests.Session()
        self._session.headers.update({"Content-Type": "application/json"})

        logger.info(f"OllamaClientを初期化しました: {self._base_url}")

    def is_available(self) -> bool:
        """
        Ollamaサーバーが利用可能かどうかを確認する。

        Returns:
            利用可能な場合はTrue、そうでない場合はFalse
        """
        try:
            response = self._session.get(
                f"{self._base_url}/api/tags",
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
            )
            return response.status_code == 200
        except (ConnectionError, Timeout, RequestException):
            return False

    def list_models(self) -> list[str]:
        """
        利用可能なOllamaモデルの一覧を取得する。

        Returns:
            モデル名のリスト（アルファベット順）

        Raises:
            OllamaConnectionError: サーバーに接続できない場合
        """
        try:
            logger.debug("Ollamaモデル一覧を取得中...")
            response = self._session.get(
                f"{self._base_url}/api/tags",
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
            )
            response.raise_for_status()

            data = response.json()
            models = [model["name"] for model in data.get("models", [])]
            sorted_models = sorted(models)

            logger.info(f"利用可能なモデル数: {len(sorted_models)}")
            return sorted_models

        except ConnectionError as e:
            raise OllamaConnectionError(self._base_url, str(e)) from e
        except Timeout as e:
            raise OllamaConnectionError(self._base_url, f"接続タイムアウト: {e}") from e
        except RequestException as e:
            raise OllamaConnectionError(self._base_url, str(e)) from e

    def stream_completion(
        self,
        prompt: str,
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
    ) -> Generator[str, None, None]:
        """
        LLMからのレスポンスをストリーミングで取得する。

        Args:
            prompt: ユーザープロンプト
            model: 使用するモデル名
            system_prompt: システムプロンプト
            temperature: 生成温度（0.0〜1.0）

        Yields:
            生成されたテキストチャンク

        Raises:
            OllamaConnectionError: サーバーに接続できない場合
            OllamaModelNotFoundError: 指定したモデルが存在しない場合
        """
        # リクエストペイロードの構築
        payload: dict = {
            "model": model,
            "prompt": prompt,
            "stream": True,
            "options": {
                "temperature": temperature,
            },
        }

        # システムプロンプトが指定されている場合は追加
        if system_prompt:
            payload["system"] = system_prompt

        logger.debug(f"ストリーミング生成開始: モデル={model}, プロンプト長={len(prompt)}")

        try:
            with self._session.post(
                f"{self._base_url}/api/generate",
                json=payload,
                stream=True,
                timeout=(CONNECT_TIMEOUT, None),  # ストリーミングは読み取りタイムアウトなし
            ) as response:
                # モデルが見つからない場合のエラーハンドリング
                if response.status_code == 404:
                    raise OllamaModelNotFoundError(model)

                response.raise_for_status()

                # NDJSONストリームをラインごとに処理
                for line in response.iter_lines():
                    if not line:
                        continue

                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        logger.warning(f"JSONパースエラー: {line}")
                        continue

                    # レスポンスのテキストチャンクを生成
                    chunk = data.get("response", "")
                    if chunk:
                        yield chunk

                    # 生成完了の確認
                    if data.get("done", False):
                        logger.debug("ストリーミング生成完了")
                        break

        except OllamaModelNotFoundError:
            raise
        except ConnectionError as e:
            raise OllamaConnectionError(self._base_url, str(e)) from e
        except Timeout as e:
            raise OllamaConnectionError(self._base_url, f"接続タイムアウト: {e}") from e
        except RequestException as e:
            raise OllamaConnectionError(self._base_url, str(e)) from e

    def complete(
        self,
        prompt: str,
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
    ) -> str:
        """
        LLMから完全なレスポンスを取得する（非ストリーミング）。

        Args:
            prompt: ユーザープロンプト
            model: 使用するモデル名
            system_prompt: システムプロンプト
            temperature: 生成温度（0.0〜1.0）

        Returns:
            生成されたテキスト全文

        Raises:
            OllamaConnectionError: サーバーに接続できない場合
            OllamaModelNotFoundError: 指定したモデルが存在しない場合
        """
        # ストリーミングからすべてのチャンクを収集して結合
        chunks = []
        for chunk in self.stream_completion(prompt, model, system_prompt, temperature):
            chunks.append(chunk)
        return "".join(chunks)

    def stream_chat(
        self,
        messages: list[dict[str, str]],
        model: str,
        system_prompt: str = "",
        temperature: float = 0.7,
    ) -> Generator[str, None, None]:
        """
        チャット形式でLLMからのレスポンスをストリーミングで取得する。

        Args:
            messages: チャット履歴（role/contentの辞書リスト）
            model: 使用するモデル名
            system_prompt: システムプロンプト
            temperature: 生成温度（0.0〜1.0）

        Yields:
            生成されたテキストチャンク

        Raises:
            OllamaConnectionError: サーバーに接続できない場合
            OllamaModelNotFoundError: 指定したモデルが存在しない場合
        """
        # チャットAPIのリクエストペイロードを構築
        payload: dict = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": temperature,
            },
        }

        # システムメッセージを先頭に挿入
        if system_prompt:
            payload["messages"] = [
                {"role": "system", "content": system_prompt}
            ] + messages

        logger.debug(f"チャットストリーミング開始: モデル={model}, メッセージ数={len(messages)}")

        try:
            with self._session.post(
                f"{self._base_url}/api/chat",
                json=payload,
                stream=True,
                timeout=(CONNECT_TIMEOUT, None),
            ) as response:
                if response.status_code == 404:
                    raise OllamaModelNotFoundError(model)

                response.raise_for_status()

                for line in response.iter_lines():
                    if not line:
                        continue

                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        logger.warning(f"JSONパースエラー: {line}")
                        continue

                    # チャットAPIのレスポンス構造に対応
                    message = data.get("message", {})
                    chunk = message.get("content", "")
                    if chunk:
                        yield chunk

                    if data.get("done", False):
                        logger.debug("チャットストリーミング完了")
                        break

        except OllamaModelNotFoundError:
            raise
        except ConnectionError as e:
            raise OllamaConnectionError(self._base_url, str(e)) from e
        except Timeout as e:
            raise OllamaConnectionError(self._base_url, f"接続タイムアウト: {e}") from e
        except RequestException as e:
            raise OllamaConnectionError(self._base_url, str(e)) from e

    def close(self) -> None:
        """HTTPセッションを閉じる"""
        self._session.close()
        logger.debug("OllamaClientのセッションを閉じました")
