"""
Built-in demos -- Show users what HAIL can do instantly.

  hail demo game        -> Snake game
  hail demo automation  -> File organizer + system report
  hail demo coding      -> Fibonacci + sorting algorithms
"""

from hail.demos.catalog import DEMOS, run_demo, list_demos

__all__ = ["DEMOS", "run_demo", "list_demos"]
