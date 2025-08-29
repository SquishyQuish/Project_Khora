# khora_rsi_c_working/kernel/tools/codebase_aggregator.py
import argparse
import os
from pathlib import Path
from datetime import datetime, timezone
import logging
import sys

# Configure a logger for this script
logger = logging.getLogger(__name__)
# Ensure basic configuration if run standalone, otherwise it inherits from main.py
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

def main():
    """
    Main execution function to run the codebase aggregator from the command line.
    """
    parser = argparse.ArgumentParser(
        description="Khora Codebase Aggregator: Combines all source files into a single text file for context."
    )
    parser.add_argument(
        "--source-dir",
        type=str,
        required=True,
        help="The root directory of the source code to aggregate.",
    )
    parser.add_argument(
        "--output-file",
        type=str,
        required=True,
        help="The path to the single output text file.",
    )
    args = parser.parse_args()

    project_root = Path(args.source_dir).resolve()
    output_file = Path(args.output_file)

    if not project_root.is_dir():
        logger.critical(
            f"The provided source directory does not exist or is not a directory: {project_root}"
        )
        sys.exit(1)

    aggregate_codebase(project_root, output_file)

def aggregate_codebase(project_root: Path, output_file: Path):
    """
    Aggregates the core application source code into a single text file.
    It focuses on the 'kernel' directory and excludes specified directories
    and files to create a clean, high-signal context.
    """
    logger.info(
        f"Starting surgical codebase aggregation from '{project_root}' to '{output_file}'"
    )
    
    # Comprehensive list of directories to completely exclude from traversal
    excluded_dirs = {
        "venv", 
        "__pycache__", 
        ".git", 
        "workshop", 
        "neo4j_data",
        ".vscode",
        "docs" # Add any other non-source directories here
    }
    
    # Explicit list of specific files to exclude by name, regardless of location
    excluded_files = {
        ".env",
        ".gitignore",
        "README.md"
    }
    
    output_file_abs = output_file.resolve()

    try:
        with open(output_file_abs, "w", encoding="utf-8") as outfile:
            timestamp_utc = datetime.now(timezone.utc).isoformat()
            outfile.write("--- khora_rsi_c_working CORE SOURCE SNAPSHOT ---\n")
            outfile.write(f"Generated: {timestamp_utc}\n")
            outfile.write(f"Source Directory: {project_root}\n")
            outfile.write("This snapshot is surgically focused on the kernel and core application logic.\n\n")

            all_files_to_include = []
            for root, dirs, files in os.walk(project_root, topdown=True):
                # Efficiently prune the directories we want to skip entirely
                dirs[:] = [d for d in dirs if d not in excluded_dirs]
                
                for file in files:
                    # Skip any file that is explicitly excluded by name
                    if file in excluded_files:
                        continue
                    
                    # Add the full path to our list for sorting later
                    all_files_to_include.append(Path(root) / file)
            
            # Sort the final list of files for a deterministic and readable output
            for file_path in sorted(all_files_to_include):
                # Final safety check to avoid including the output file in itself
                if file_path.resolve() == output_file_abs:
                    continue
                
                relative_path = file_path.relative_to(project_root)
                try:
                    content = file_path.read_text(encoding="utf-8")
                    
                    relative_path_str = relative_path.as_posix()
                    outfile.write(f"--- START OF FILE: {relative_path_str} ---\n")
                    outfile.write(content)
                    if not content.endswith("\n"):
                        outfile.write("\n")
                    outfile.write(f"--- END OF FILE: {relative_path_str} ---\n\n")
                    
                except Exception as e:
                    logger.warning(f"Skipping file '{relative_path}' due to read error: {e}")

        logger.info(f"Core source aggregation complete. Output written to '{output_file_abs}'.")

    except Exception as e:
        logger.critical(f"Fatal error during codebase aggregation: {e}", exc_info=True)
        raise

if __name__ == "__main__":
    main()