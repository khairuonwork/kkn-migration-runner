from __future__ import annotations

import sys

from .tui import run_tui


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in {"-h", "--help"}:
        print("Jalankan 'kkn-migration' tanpa argumen untuk membuka menu.")
        return 0

    if len(sys.argv) > 1:
        print("CLI ini menggunakan menu interaktif. Jalankan tanpa argumen.")
        return 1

    return run_tui()

