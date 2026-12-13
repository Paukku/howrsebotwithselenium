"""One-off helper: turn print(...) calls into logging calls. Do not commit this file.

Usage (from the repository root):
  python convert_prints.py            # dry run: lists what would change
  python convert_prints.py --apply    # writes the changes

A print call with one argument becomes logger.info(...), or logger.warning(...) when its
text sounds like a failure. Calls with several arguments or keywords (print("a", b),
print(..., end="")) are only listed: change those by hand. input() is left alone.
Each changed file also gets "import logging" and logger = logging.getLogger(__name__).
"""

import argparse
import ast
from pathlib import Path

WARNING_WORDS = (
  "epäonnistui", "virhe", "failed", "error", "ei löytynyt", "ei voitu",
  "ei onnistunut", "ei tueta", "ei vielä tueta", "varoitus",
)
SKIP_DIRS = {".venv", "venv", ".git", "__pycache__", "tests", ".pytest_cache", ".ruff_cache", "logs"}


def python_files(root):
  for path in sorted(root.rglob("*.py")):
    if not SKIP_DIRS & set(path.relative_to(root).parts) and path.name != "convert_prints.py":
      yield path


def is_print(node):
  return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print"


def convert(source):
  """Returns (new_source, converted, skipped), where skipped is a list of line numbers."""
  tree = ast.parse(source)
  prints = [node for node in ast.walk(tree) if is_print(node)]
  lines = source.splitlines(keepends=True)
  converted, skipped = [], []

  for node in sorted(prints, key=lambda n: (n.lineno, n.col_offset), reverse=True):
    if len(node.args) != 1 or node.keywords:
      skipped.append(node.lineno)
      continue
    text = (ast.get_source_segment(source, node.args[0]) or "").lower()
    level = "warning" if any(word in text for word in WARNING_WORDS) else "info"
    line = lines[node.lineno - 1]
    start = node.col_offset  # character offset of "print" (the file is read as text)
    assert line[start:start + 5] == "print"
    lines[node.lineno - 1] = line[:start] + f"logger.{level}" + line[start + 5:]
    converted.append((node.lineno, level))

  if not converted:
    return source, [], sorted(skipped)

  imports = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
  has_logger = any(
    isinstance(n, ast.Assign) and any(getattr(t, "id", None) == "logger" for t in n.targets)
    for n in tree.body
  )
  has_import = any(
    isinstance(n, ast.Import) and any(a.name == "logging" for a in n.names) for n in imports
  )
  if not imports:
    at = _after_docstring(tree)
    block = ["import logging\n", "\n", "logger = logging.getLogger(__name__)\n", "\n"]
    lines[at:at] = (["\n"] if at else []) + block
  else:
      if not has_logger:
          at = imports[-1].end_lineno
          lines[at:at] = ["\n", "logger = logging.getLogger(__name__)\n", "\n"]
      if not has_import:
          at = imports[0].lineno - 1
          lines[at:at] = ["import logging\n"]

  result = "".join(lines)
  ast.parse(result)  # the result must still be valid Python
  return result, sorted(converted), sorted(skipped)


def _after_docstring(tree):
  first = tree.body[0] if tree.body else None
  if isinstance(first, ast.Expr) and isinstance(getattr(first, "value", None), ast.Constant):
      return first.end_lineno
  return 0


def main():
  parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  parser.add_argument("--apply", action="store_true", help="write the changes")
  args = parser.parse_args()

  total = 0
  for path in python_files(Path(".")):
      source = path.read_text(encoding="utf-8")
      new_source, converted, skipped = convert(source)
      if not converted and not skipped:
          continue
      total += len(converted)
      for lineno, level in converted:
          print(f"{path}:{lineno}: print -> logger.{level}")
      for lineno in skipped:
          print(f"{path}:{lineno}: NOT CHANGED, convert by hand (several arguments)")
      if args.apply and converted:
          path.write_text(new_source, encoding="utf-8")

  print(f"\n{total} print call(s) {'converted' if args.apply else 'would be converted'}.")
  if not args.apply:
      print("Run again with --apply to write the changes.")


if __name__ == "__main__":
  main()