# khora_rsi_c_working/kernel/ingest_codebase.py
# The Scribe of Worlds v2.2: A generic, AST-based codebase parser, now location-aware and reusable.

import ast
import json
import os
import argparse
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List, Union


class CodeParser(ast.NodeVisitor):
    """
    An AST Node Visitor that extracts structural information from a Python module,
    including imports, classes, and functions (sync and async).
    """

    def __init__(self):
        self.classes: List[Dict[str, Any]] = []
        self.functions: List[Dict[str, Any]] = []
        self.current_class: Dict[str, Any] | None = None

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        class_info = {
            "name": node.name,
            "docstring": ast.get_docstring(node) or "",
            "methods": [],
        }
        self.classes.append(class_info)
        self.current_class = class_info
        self.generic_visit(node)  # Visit children to find methods
        self.current_class = None

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Handles synchronous functions and methods."""
        func_info = self._extract_function_details(node, is_async=False)
        if self.current_class:
            self.current_class["methods"].append(func_info)
        else:
            self.functions.append(func_info)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Handles asynchronous functions and methods."""
        func_info = self._extract_function_details(node, is_async=True)
        if self.current_class:
            self.current_class["methods"].append(func_info)
        else:
            self.functions.append(func_info)

    def _extract_function_details(
        self, node: Union[ast.FunctionDef, ast.AsyncFunctionDef], is_async: bool
    ) -> Dict[str, Any]:
        """Helper to extract common details from a function node."""
        return {
            "name": node.name,
            "signature": f"({', '.join(arg.arg for arg in node.args.args)})",
            "docstring": ast.get_docstring(node) or "",
            "is_async": is_async,
        }

def parse_project_to_dict(project_root: Path) -> Dict[str, Any]:
    """
    Parses an entire Python project directory into a structured dictionary.
    Excludes specified directories like 'venv', 'workshop', etc.
    Returns a dictionary including project metadata and module data.
    """
    module_data: List[Dict[str, Any]] = []
    excluded_dirs = {"venv", "__pycache__", ".git", "workshop", "neo4j_data", ".vscode", "docs"} # Added .vscode, docs
    excluded_files = {".env", ".gitignore", "README.md"} # Added common excluded files

    for root, dirs, files in os.walk(project_root):
        # Exclude specified directories from traversal
        dirs[:] = [d for d in dirs if d not in excluded_dirs]

        for file in files:
            if not file.endswith(".py") or file in excluded_files: # Exclude non-Python files and specific files
                continue

            file_path = Path(root) / file
            relative_path = file_path.relative_to(project_root)

            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()

                tree = ast.parse(content)
                parser = CodeParser()
                parser.visit(tree)

                module_info = {
                    "file_path": str(relative_path).replace("\\", "/"),
                    "classes": parser.classes,
                    "functions": parser.functions,
                    "raw_content": content # UNIFIED: Include raw content for later LLM processing
                }
                module_data.append(module_info)
            except Exception as e:
                print(f"  - [WARNING] Could not parse file {relative_path}: {e}")

    snapshot = {
        "schema_version": "2.2", # Updated schema version
        "ingestion_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "project_name": project_root.name,
        "modules": module_data,
    }
    return snapshot


def main():
    """
    Main execution function. Parses command-line arguments, runs the parsing,
    and saves the final codebase snapshot.
    """
    parser = argparse.ArgumentParser(
        description="Scribe of Worlds v2.2: A generic codebase parser for Khora-Prime."
    )
    parser.add_argument(
        "--source-dir",
        type=str,
        required=True,
        help="The root directory of the source code to parse (e.g., C:\\Users\\rober\\khora_rsi_c_working).",
    )
    parser.add_argument(
        "--output-file",
        type=str,
        required=True,
        help="The path to the output JSON file (e.g., workshop/structure_snapshot.json).",
    )
    args = parser.parse_args()

    project_root_to_parse = Path(args.source_dir).resolve()
    output_file = Path(args.output_file)

    if not project_root_to_parse.is_dir():
        print(
            f"[FATAL] The provided source directory does not exist or is not a directory: {project_root_to_parse}"
        )
        return

    print(
        f"[Scribe of Worlds] Initiating codebase snapshot for: {project_root_to_parse}"
    )

    snapshot = parse_project_to_dict(project_root_to_parse)

    print(f"\n[Scribe of Worlds] Writing snapshot to '{output_file}'...")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2)

    print("[Scribe of Worlds] Snapshot successfully forged.")

if __name__ == "__main__":
    main()