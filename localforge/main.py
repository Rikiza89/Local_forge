"""
LocalForgeのエントリーポイント

このスクリプトを実行してLocalForgeアプリケーションを起動する。
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path


def setup_logging() -> None:
    """
    アプリケーションのロギングを設定する。

    コンソールにINFOレベル以上のログを出力する。
    プロジェクトロード後にRotatingFileHandlerが追加される。
    """
    # ルートロガーの設定
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    # コンソールハンドラー
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
    )
    root_logger.addHandler(console_handler)


def main() -> None:
    """
    LocalForgeアプリケーションのメインエントリーポイント。

    ロギングを設定し、メインウィンドウを起動する。
    """
    setup_logging()
    logger = logging.getLogger(__name__)

    logger.info("LocalForgeを起動中...")

    try:
        # Tkinterの可用性を確認
        import tkinter as tk
        tk.Tk().destroy()
    except Exception as e:
        print(f"エラー: Tkinterが利用できません: {e}", file=sys.stderr)
        print("Tkinterをインストールしてください（例: sudo apt-get install python3-tk）", file=sys.stderr)
        sys.exit(1)

    try:
        from localforge.interface.main_window import MainWindow
        window = MainWindow()
        window.run()
    except KeyboardInterrupt:
        logger.info("ユーザーによって終了されました")
    except Exception as e:
        logger.exception(f"予期しないエラーが発生しました: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
