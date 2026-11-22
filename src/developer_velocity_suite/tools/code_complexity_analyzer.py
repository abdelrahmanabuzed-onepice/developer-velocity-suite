"""Python source code metrics, SLOC profiler, and cyclomatic complexity analyzer."""

import argparse
import ast
import json
import os
import sys
from typing import Any, Dict, List, Optional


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


def _analyze_file(file_path: str) -> Dict[str, Any]:
    """Calculate SLOC, comments, blanks, and cyclomatic complexity for a Python source file."""
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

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
        "file": file_path,
        "total_lines": total_lines,
        "source_lines_of_code": code_lines,
        "comment_lines": comment_lines,
        "blank_lines": blank_lines,
        "comment_ratio_percent": comment_ratio,
        "module_cyclomatic_complexity": module_complexity,
        "functions": functions,
        "function_count": len(functions),
    }


def execute_code_complexity_analyzer(
    target_path: str,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Analyze code complexity metrics across single files or repository directory trees.

    Args:
        target_path: Python file or directory containing Python files.
        output_path: Optional destination to write JSON complexity metrics report.

    Returns:
        Structured dictionary reporting SLOC and complexity metrics.
    """
    target_path = os.path.abspath(target_path)
    py_files: List[str] = []

    if os.path.isfile(target_path):
        py_files.append(target_path)
    elif os.path.isdir(target_path):
        for root, _, files in os.walk(target_path):
            if any(p in root for p in ("__pycache__", ".git", "venv", ".pytest_cache")):
                continue
            for f in files:
                if f.endswith(".py"):
                    py_files.append(os.path.join(root, f))
    else:
        raise FileNotFoundError(f"Target not found: {target_path}")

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
        "target_path": target_path,
        "files_analyzed": len(py_files),
        "total_sloc": total_sloc,
        "total_comments": total_comments,
        "total_functions": total_functions,
        "file_metrics": file_reports,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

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
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
