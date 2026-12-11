"""Python source code metrics, SLOC profiler, and cyclomatic complexity analyzer."""

from __future__ import annotations

import argparse
import ast
import json
import os
import stat
import sys
from typing import Any, Dict, List, Optional

from developer_velocity_suite.tools._privacy import (
    _MAX_DEV_FILE_BYTES,
    atomic_write_text,
    has_control_chars,
    has_symlink_or_reparse_ancestor,
    is_symlink_or_reparse,
    read_safe_input_bytes,
    sanitize_url_and_ips,
    validate_safe_output_path,
)


class ComplexityVisitor(ast.NodeVisitor):
    """AST visitor calculating McCabe cyclomatic complexity per function and module."""

    def __init__(self):
        self.complexity = 1
        self.functions: List[Dict[str, Any]] = []

    def visit_FunctionDef(self, node: ast.FunctionDef):
        fn_visitor = ComplexityVisitor()
        # Visit inner body
        for child in node.body:
            fn_visitor.visit(child)
        self.functions.append({
            "name": node.name,
            "line": node.lineno,
            "complexity": fn_visitor.complexity,
        })
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        fn_visitor = ComplexityVisitor()
        for child in node.body:
            fn_visitor.visit(child)
        self.functions.append({
            "name": node.name,
            "line": node.lineno,
            "complexity": fn_visitor.complexity,
        })
        self.generic_visit(node)

    def visit_If(self, node: ast.If):
        self.complexity += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While):
        self.complexity += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For):
        self.complexity += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor):
        self.complexity += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler):
        self.complexity += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp):
        # Each 'and' / 'or' condition adds 1 decision path
        self.complexity += len(node.values) - 1
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp):
        self.complexity += 1
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension):
        self.complexity += len(node.ifs)
        self.generic_visit(node)

    def visit_match_case(self, node: Any):
        self.complexity += 1
        self.generic_visit(node)


def _analyze_file(file_path: str) -> Dict[str, Any]:
    """Calculate SLOC, comments, blanks, and cyclomatic complexity for a Python source file."""
    source_text = read_safe_input_bytes(file_path, field_name="file_path").decode("utf-8", errors="replace")
    lines = source_text.splitlines(keepends=True)

    total_lines = len(lines)
    blank_lines = 0
    comment_lines = 0
    code_lines = 0

    for line in lines:
        stripped = line.strip()
        if not stripped:
            blank_lines += 1
        elif stripped.startswith("#"):
            comment_lines += 1
        else:
            code_lines += 1

    comment_ratio = round((comment_lines / total_lines * 100) if total_lines > 0 else 0.0, 2)

    # AST parsing for cyclomatic complexity
    try:
        source_text = "".join(lines)
        tree = ast.parse(source_text, filename=file_path)
        visitor = ComplexityVisitor()
        visitor.visit(tree)
        module_complexity = visitor.complexity
        functions = visitor.functions
    except Exception as ex:
        module_complexity = 1
        functions = []

    return {
        "file": sanitize_url_and_ips(file_path),
        "total_lines": total_lines,
        "source_lines_of_code": code_lines,
        "comment_lines": comment_lines,
        "blank_lines": blank_lines,
        "comment_ratio_percent": comment_ratio,
        "module_cyclomatic_complexity": module_complexity,
        "functions": functions,
        "function_count": len(functions),
    }


_SKIP_DIRS = frozenset({"__pycache__", ".git", "venv", ".venv", ".pytest_cache", "node_modules", "build", "dist"})


_is_reparse_or_symlink = is_symlink_or_reparse


def execute_code_complexity_analyzer(
    target_path: str,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Analyze code complexity metrics across single files or repository directory trees."""
    if not isinstance(target_path, str) or not target_path.strip() or has_control_chars(target_path):
        raise ValueError("Invalid empty or control-character target_path.")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")
    target_path = os.path.abspath(target_path)
    if _is_reparse_or_symlink(target_path) or has_symlink_or_reparse_ancestor(target_path):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse target_path: {target_path}"))
    py_files: List[str] = []

    if os.path.isfile(target_path):
        py_files.append(target_path)
    elif os.path.isdir(target_path):
        for root, dirs, files in os.walk(target_path, followlinks=False):
            dirs[:] = [
                d for d in sorted(dirs)
                if d not in _SKIP_DIRS and not _is_reparse_or_symlink(os.path.join(root, d))
            ]
            for f in sorted(files):
                fpath = os.path.join(root, f)
                if not f.endswith(".py") or _is_reparse_or_symlink(fpath):
                    continue
                try:
                    st = os.lstat(fpath)
                except OSError:
                    continue
                st_mode = getattr(st, "st_mode", 0)
                if (not st_mode or stat.S_ISREG(st_mode)) and getattr(st, "st_size", 0) <= _MAX_DEV_FILE_BYTES:
                    py_files.append(fpath)
    else:
        raise FileNotFoundError(sanitize_url_and_ips(f"Target not found: {target_path}"))

    file_reports: List[Dict[str, Any]] = []
    total_sloc = 0
    total_comments = 0
    total_functions = 0

    for pf in py_files:
        rep = _analyze_file(pf)
        total_sloc += rep["source_lines_of_code"]
        total_comments += rep["comment_lines"]
        total_functions += rep["function_count"]
        file_reports.append(rep)

    result = {
        "status": "success",
        "target_path": sanitize_url_and_ips(target_path),
        "files_analyzed": len(py_files),
        "total_sloc": total_sloc,
        "total_comments": total_comments,
        "total_functions": total_functions,
        "file_metrics": file_reports,
    }

    if output_path:
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Python source code metrics, SLOC profiler, and cyclomatic complexity analyzer."
    )
    parser.add_argument("--target", "-t", default=".", help="Path to Python file or source directory")
    parser.add_argument("--output", "-o", help="Path to write JSON metrics report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_code_complexity_analyzer(
            target_path=args.target,
            output_path=args.output,
        )
        print(f"Analyzed {res['files_analyzed']} Python files: {res['total_sloc']} SLOC, {res['total_functions']} functions, {res['total_comments']} comments")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
