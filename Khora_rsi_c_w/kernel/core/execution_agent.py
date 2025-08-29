# khora_rsi_c_working/kernel/core/execution_agent.py

import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, Optional, List
import shutil
from datetime import datetime, timezone
import sys

from .noetic_bus import Message, NoeticBus


class ExecutionAgent:
    """
    The system's 'hands'. This is the ONLY component with the authority and logic
    to interact with the file system. It performs actions based on explicit,
    validated mandates from the Orchestrator. It now maintains a session log
    of all files it modifies. MODIFIED: Now includes a dedicated method for applying code modifications
    to a staging directory, separate from general file writes.
    MODIFIED: Now provides specific, machine-readable error types for enhanced sensory fidelity.
    """

    def __init__(self, name: str, bus: NoeticBus, kernel_dir: Path, workshop_dir: Path):
        """
        Initializes the ExecutionAgent. Args:
            name (str): The unique identifier for this agent on the NoeticBus.
            bus (NoeticBus): The instance of the NoeticBus for communication.
            kernel_dir (Path): The absolute path to the root directory of the kernel.
            workshop_dir (Path): The absolute path to the root directory within which
                                 all file operations must be confined for security.
        """
        self.name = name
        self.bus = bus
        self.kernel_dir = kernel_dir.resolve()
        self.workshop_dir = workshop_dir.resolve()
        self.atomic_swap_staging_dir = (
            self.kernel_dir.parent / "khora_rsi_c_working_next"
        )
        self.code_modification_staging_area_in_workshop = (
            self.workshop_dir / "deployment_staging"
        )

        self.logger = logging.getLogger(f"agent.{name}")
        self.session_log: List[str] = []
        self.logger.info(
            f"ExecutionAgent '{self.name}' initialized. Workshop directory: {self.workshop_dir}, Atomic Swap Staging directory: {self.atomic_swap_staging_dir}, Code Mod Staging Area: {self.code_modification_staging_area_in_workshop}"
        )
        self.bus.register(self.name, self)

    async def handle_message(self, message: Message):
        """
        Handles incoming execution requests from the NoeticBus. Dispatches to specific internal methods based on message type.
        """
        self.logger.info(
            f"[{self.name}] Received message from {message.sender}: Type={message.message_type}, CorrID={message.correlation_id}"
        )

        response_payload: Dict[str, Any] = {}
        message_type_to_send: str = ""

        if message.message_type == "WRITE_FILE_REQUEST":
            file_path_str = message.payload_data.get("file_path")
            content = message.payload_data.get("content")
            response_payload = await self._write_file(file_path_str, content)
            message_type_to_send = "WRITE_FILE_RESPONSE"

        elif message.message_type == "BACKUP_FILE_REQUEST":
            file_path_str = message.payload_data.get("file_path")
            response_payload = await self._backup_file(file_path_str)
            message_type_to_send = "BACKUP_FILE_RESPONSE"

        elif message.message_type == "READ_FILE_REQUEST":
            file_path_str = message.payload_data.get("file_path")
            response_payload = await self._read_file(file_path_str)
            message_type_to_send = "READ_FILE_RESPONSE"

        elif message.message_type == "RESTORE_LKGC_REQUEST":
            snapshot_path_str = message.payload_data.get("snapshot_path")
            response_payload = await self._restore_lkgc(snapshot_path_str)
            message_type_to_send = "RESTORE_LKGC_RESPONSE"

        elif message.message_type == "CLEAR_SESSION_LOG_REQUEST":
            self.session_log.clear()
            self.logger.info(f"[{self.name}] Session modification log cleared.")
            response_payload = {"status": "SUCCESS", "message": "Session log cleared."}
            message_type_to_send = "CLEAR_SESSION_LOG_RESPONSE"

        elif message.message_type == "GET_MODIFIED_FILES_REQUEST":
            self.logger.info(f"[{self.name}] Providing session modification log.")
            response_payload = {
                "status": "SUCCESS",
                "modified_files": self.session_log.copy(),
            }
            message_type_to_send = "GET_MODIFIED_FILES_RESPONSE"

        elif message.message_type == "APPLY_CODE_MODIFICATION_REQUEST":
            file_path_relative_to_app_root = message.payload_data.get("file_path")
            content = message.payload_data.get("content")
            response_payload = await self._apply_code_modification(
                file_path_relative_to_app_root, content
            )
            message_type_to_send = "APPLY_CODE_MODIFICATION_RESPONSE"

        elif message.message_type == "PERFORM_ATOMIC_SWAP_REQUEST":
            response_payload = await self._perform_atomic_swap()
            message_type_to_send = "PERFORM_ATOMIC_SWAP_RESPONSE"

        elif message.message_type == "CLEANUP_OLD_CODEBASE_REQUEST":
            response_payload = await self._cleanup_old_codebase()
            message_type_to_send = "CLEANUP_OLD_CODEBASE_RESPONSE"

        elif message.message_type == "RUN_PYTHON_SCRIPT_REQUEST":
            script_path_str = message.payload_data.get("script_path")
            response_payload = await self._run_python_script(script_path_str)
            message_type_to_send = "RUN_PYTHON_SCRIPT_RESPONSE"

        else:
            self.logger.warning(
                f"[{self.name}] Received unhandled message type: {message.message_type}. Sending ACK_UNHANDLED."
            )
            response_payload = {
                "status": "ERROR",
                "message": f"Unhandled message type: {message.message_type}",
                "original_message_type": message.message_type,
            }
            message_type_to_send = "ACK_UNHANDLED"

        await self.bus.send_message(
            sender=self.name,
            recipient=message.sender,
            message_type=message_type_to_send,
            payload_data=response_payload,
            response_to_correlation_id=message.correlation_id,
        )
        self.logger.info(
            f"[{self.name}] Sent response for CorrID: {message.correlation_id} (Type: {message_type_to_send})"
        )

    async def _write_file(self, file_path_str: str, content: str) -> Dict[str, Any]:
        """
        Safely writes content to a file within the project's workshop directory.
        This method is for general file operations, not self-modifications.
        """
        if not file_path_str or not isinstance(file_path_str, str):
            self.logger.error("Attempted file write with invalid or empty file_path.")
            return {
                "status": "ERROR",
                "message": "File path must be a non-empty string.",
                "error_type": "INVALID_ARGUMENT",
            }
        if not isinstance(content, str):
            self.logger.error(
                f"Attempted file write to '{file_path_str}' with non-string content."
            )
            return {
                "status": "ERROR",
                "message": "Content must be a string.",
                "error_type": "INVALID_ARGUMENT",
            }

        target_path = self._resolve_and_validate_path(
            file_path_str, "write_workshop", base_dir=self.workshop_dir
        )
        if not target_path:
            return {
                "status": "ERROR",
                "message": "Invalid or insecure file path for workshop write.",
                "error_type": "SECURITY_VIOLATION",
            }

        try:
            parent_dir = target_path.parent
            await asyncio.to_thread(parent_dir.mkdir, parents=True, exist_ok=True)

            self.logger.info(
                f"[{self.name}] Preparing to write {len(content)} bytes to {target_path} (Workshop).."
            )
            await asyncio.to_thread(target_path.write_text, content, encoding="utf-8")

            self.logger.info(f"[{self.name}] Successfully wrote file: {target_path}")

            if str(target_path) not in self.session_log:
                self.session_log.append(str(target_path))
                self.logger.info(
                    f"[{self.name}] Path '{target_path}' added to session modification log."
                )

            return {
                "status": "SUCCESS",
                "path": str(target_path),
                "bytes_written": len(content),
            }

        except PermissionError as e:
            self.logger.error(
                f"[{self.name}] Permission denied while writing to '{target_path}': {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Permission denied: {e}",
                "error_type": "PERMISSION_DENIED",
            }
        except IsADirectoryError as e:
            self.logger.error(
                f"[{self.name}] Cannot write to '{target_path}' because it is a directory: {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Path is a directory, not a file: {e}",
                "error_type": "IS_A_DIRECTORY",
            }
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to write file at '{file_path_str}' (Workshop): {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"An unexpected error occurred during file write: {e}",
                "error_type": "UNEXPECTED_ERROR",
            }

    async def _apply_code_modification(
        self, file_path_relative_to_app_root: str, content: str
    ) -> Dict[str, Any]:
        """
        Applies a code modification by writing content to the *staging* directory within the workshop.
        """
        if not file_path_relative_to_app_root or not isinstance(
            file_path_relative_to_app_root, str
        ):
            self.logger.error(
                "Attempted code modification with invalid or empty file_path."
            )
            return {
                "status": "ERROR",
                "message": "File path must be a non-empty string.",
                "error_type": "INVALID_ARGUMENT",
            }
        if not isinstance(content, str):
            self.logger.error(
                f"Attempted code modification to '{file_path_relative_to_app_root}' with non-string content."
            )
            return {
                "status": "ERROR",
                "message": "Content must be a string.",
                "error_type": "INVALID_ARGUMENT",
            }

        target_path = self._resolve_and_validate_path(
            file_path_relative_to_app_root,
            "write_code_mod_staging",
            base_dir=self.code_modification_staging_area_in_workshop,
        )
        if not target_path:
            return {
                "status": "ERROR",
                "message": "Invalid or insecure file path for code modification staging.",
                "error_type": "SECURITY_VIOLATION",
            }

        try:
            parent_dir = target_path.parent
            await asyncio.to_thread(parent_dir.mkdir, parents=True, exist_ok=True)

            self.logger.info(
                f"[{self.name}] Preparing to write {len(content)} bytes to {target_path} (Code Modification Staging).."
            )
            await asyncio.to_thread(target_path.write_text, content, encoding="utf-8")

            self.logger.info(
                f"[{self.name}] Successfully wrote code modification to staging: {target_path}"
            )

            if str(target_path) not in self.session_log:
                self.session_log.append(str(target_path))
                self.logger.info(
                    f"[{self.name}] Staging path '{target_path}' added to session modification log."
                )

            return {
                "status": "SUCCESS",
                "path": str(target_path),
                "bytes_written": len(content),
            }

        except PermissionError as e:
            self.logger.error(
                f"[{self.name}] Permission denied for code modification at '{target_path}': {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Permission denied: {e}",
                "error_type": "PERMISSION_DENIED",
            }
        except IsADirectoryError as e:
            self.logger.error(
                f"[{self.name}] Cannot apply code modification to '{target_path}' (it is a directory): {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Path is a directory, not a file: {e}",
                "error_type": "IS_A_DIRECTORY",
            }
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to apply code modification to '{file_path_relative_to_app_root}' (Code Modification Staging): {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"An unexpected error occurred during code modification: {e}",
                "error_type": "UNEXPECTED_ERROR",
            }

    def _resolve_and_validate_path(
        self, path_str: str, operation_type: str, base_dir: Path
    ) -> Optional[Path]:
        """
        Resolves a relative path and validates it against security boundaries based on operation type.
        """
        if ".." in path_str or "~" in path_str:
            self.logger.error(
                f"SECURITY: Path traversal or home directory reference attempt denied for path: '{path_str}'"
            )
            return None

        target_path = base_dir.joinpath(path_str).resolve()

        if not target_path.is_relative_to(base_dir):
            self.logger.error(
                f"SECURITY: Path '{path_str}' resolved to '{target_path}' which is outside of allowed base directory '{base_dir}' for '{operation_type}' operation."
            )
            return None

        if operation_type == "write_workshop":
            if not target_path.is_relative_to(self.workshop_dir):
                self.logger.error(
                    f"SECURITY: 'write_workshop' operation for path '{path_str}' is outside of the workshop directory '{self.workshop_dir}'."
                )
                return None
        elif operation_type == "write_code_mod_staging":
            if not target_path.is_relative_to(
                self.code_modification_staging_area_in_workshop
            ):
                self.logger.error(
                    f"SECURITY: 'write_code_mod_staging' operation for path '{path_str}' is outside of the dedicated code modification staging area '{self.code_modification_staging_area_in_workshop}'."
                )
                return None
        elif operation_type == "read":
            app_root = self.kernel_dir.parent
            if not (
                target_path.is_relative_to(self.workshop_dir)
                or target_path.is_relative_to(self.kernel_dir)
                or target_path.is_relative_to(app_root)
            ):
                self.logger.error(
                    f"SECURITY: 'read' operation for path '{path_str}' is outside of allowed directories (workshop, kernel, or app root)."
                )
                return None
        elif operation_type == "atomic_swap_context":
            if not (
                target_path == self.atomic_swap_staging_dir
                or target_path == self.kernel_dir.parent / "khora_rsi_c_working"
                or target_path == self.kernel_dir.parent / "khora_rsi_c_working_old"
            ):
                self.logger.error(
                    f"SECURITY: 'atomic_swap_context' operation attempting to resolve path '{path_str}' outside of critical deployment directories."
                )
                return None

        return target_path

    async def _backup_file(self, file_path_str: str) -> Dict[str, Any]:
        """Creates a .bak copy of a single file if it exists."""
        app_root = self.kernel_dir.parent
        target_path = self._resolve_and_validate_path(
            file_path_str, "read", base_dir=app_root
        )
        if not target_path:
            return {
                "status": "ERROR",
                "message": "Invalid or insecure file path for backup.",
                "error_type": "SECURITY_VIOLATION",
            }

        try:
            if not await asyncio.to_thread(target_path.exists):
                msg = f"Backup not needed: file does not exist at {target_path}"
                self.logger.info(f"[{self.name}] {msg}")
                return {
                    "status": "SUCCESS",
                    "message": msg,
                    "action": "none",
                    "error_type": "NONE",
                }  # Added error_type
            if not await asyncio.to_thread(
                target_path.is_file
            ):  # Added check for directory
                msg = (
                    f"Backup not needed: path {target_path} is a directory, not a file."
                )
                self.logger.info(f"[{self.name}] {msg}")
                return {
                    "status": "SUCCESS",
                    "message": msg,
                    "action": "none",
                    "error_type": "IS_A_DIRECTORY",
                }  # Added error_type

            backup_dir = self.workshop_dir / "lkgc_backups"
            await asyncio.to_thread(backup_dir.mkdir, parents=True, exist_ok=True)

            source_to_backup = app_root / "khora_rsi_c_working"
            if not await asyncio.to_thread(source_to_backup.exists):
                msg = f"Backup not needed: source directory {source_to_backup} does not exist."
                self.logger.info(f"[{self.name}] {msg}")
                return {
                    "status": "SUCCESS",
                    "message": msg,
                    "action": "none",
                    "error_type": "FILE_NOT_FOUND",
                }  # Added error_type

            timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
            archive_base_name = f"khora_rsi_c_working_backup_{timestamp}"
            archive_path_with_name = backup_dir / archive_base_name

            self.logger.info(
                f"[{self.name}] Creating Tier 1 backup of {source_to_backup} to {archive_path_with_name}.tar.gz"
            )
            archive_full_path = await asyncio.to_thread(
                shutil.make_archive,
                str(archive_path_with_name),
                "gztar",
                str(app_root),
                "khora_rsi_c_working",
            )
            self.logger.info(
                f"[{self.name}] Successfully created archive: {archive_full_path}"
            )
            return {
                "status": "SUCCESS",
                "path": archive_full_path,
                "action": "created",
                "error_type": "NONE",
            }  # Added error_type

        except FileNotFoundError as e:  # Specific exception
            self.logger.error(
                f"[{self.name}] File not found during backup for '{file_path_str}': {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": str(e),
                "error_type": "FILE_NOT_FOUND",
            }
        except PermissionError as e:  # Specific exception
            self.logger.error(
                f"[{self.name}] Permission denied during backup for '{file_path_str}': {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": str(e),
                "error_type": "PERMISSION_DENIED",
            }
        except shutil.Error as e:  # Specific exception for shutil operations
            self.logger.error(
                f"[{self.name}] Shutil error during backup for '{file_path_str}': {e}",
                exc_info=True,
            )
            return {"status": "ERROR", "message": str(e), "error_type": "SHUTIL_ERROR"}
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to create Tier 1 backup for '{file_path_str}': {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": str(e),
                "error_type": "UNEXPECTED_ERROR",
            }

    async def _read_file(self, file_path_str: str) -> Dict[str, Any]:
        """
        Safely reads content from a file within the project's allowed directories.
        """
        if not file_path_str or not isinstance(file_path_str, str):
            self.logger.error("Attempted file read with invalid or empty file_path.")
            return {
                "status": "ERROR",
                "message": "File path must be a non-empty string.",
                "error_type": "INVALID_ARGUMENT",
            }

        target_path = self._resolve_and_validate_path(
            file_path_str, "read", base_dir=self.workshop_dir
        )
        if not target_path:
            app_root = self.kernel_dir.parent
            target_path = self._resolve_and_validate_path(
                file_path_str, "read", base_dir=app_root
            )
            if not target_path:
                return {
                    "status": "ERROR",
                    "message": "Invalid or insecure file path for read operation.",
                    "error_type": "SECURITY_VIOLATION",
                }

        try:
            if not await asyncio.to_thread(target_path.is_file):
                self.logger.warning(
                    f"[{self.name}] Attempted to read non-existent file or a directory: {target_path}"
                )
                return {
                    "status": "ERROR",
                    "message": "File not found or is a directory.",
                    "error_type": "FILE_NOT_FOUND",
                }

            self.logger.info(
                f"[{self.name}] Preparing to read file from {target_path}..."
            )
            content = await asyncio.to_thread(target_path.read_text, encoding="utf-8")

            self.logger.info(
                f"[{self.name}] Successfully read file: {target_path}, {len(content)} bytes."
            )
            return {
                "status": "SUCCESS",
                "path": str(target_path),
                "content": content,
                "bytes_read": len(content),
                "error_type": "NONE",
            }  # Added error_type

        except FileNotFoundError:
            self.logger.error(f"[{self.name}] File not found at '{file_path_str}'.")
            return {
                "status": "ERROR",
                "message": f"File not found: {file_path_str}",
                "error_type": "FILE_NOT_FOUND",
            }
        except PermissionError as e:
            self.logger.error(
                f"[{self.name}] Permission denied while reading '{file_path_str}': {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Permission denied: {e}",
                "error_type": "PERMISSION_DENIED",
            }
        except IsADirectoryError as e:
            self.logger.error(
                f"[{self.name}] Cannot read '{file_path_str}' (it is a directory): {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Path is a directory, not a file: {e}",
                "error_type": "IS_A_DIRECTORY",
            }
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to read file at '{file_path_str}': {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"An unexpected error occurred during file read: {e}",
                "error_type": "UNEXPECTED_ERROR",
            }

    async def _restore_lkgc(self, snapshot_path_str: str) -> Dict[str, Any]:
        """
        Restores the entire khora_rsi_c_working directory from a specified LKGC snapshot.
        """
        lkgc_backup_base = "lkgc_backups/"
        if not snapshot_path_str.startswith(lkgc_backup_base):
            self.logger.critical(
                f"SECURITY VIOLATION: Attempted LKGC restore from invalid path: '{snapshot_path_str}'."
            )
            return {
                "status": "ERROR",
                "message": "Invalid LKGC snapshot path.",
                "error_type": "SECURITY_VIOLATION",
            }

        snapshot_path = self.workshop_dir.joinpath(snapshot_path_str).resolve()
        if not snapshot_path.is_relative_to(self.workshop_dir):
            self.logger.critical(
                f"SECURITY VIOLATION: Resolved snapshot path '{snapshot_path}' is outside workshop."
            )
            return {
                "status": "ERROR",
                "message": "Invalid or insecure LKGC snapshot path.",
                "error_type": "SECURITY_VIOLATION",
            }

        target_app_root = self.kernel_dir.parent
        live_code_dir = target_app_root / "khora_rsi_c_working"

        try:
            if not await asyncio.to_thread(snapshot_path.exists):
                self.logger.error(f"LKGC snapshot not found at {snapshot_path}")
                return {
                    "status": "ERROR",
                    "message": f"LKGC snapshot not found at {snapshot_path}",
                    "error_type": "FILE_NOT_FOUND",
                }
            if not await asyncio.to_thread(
                snapshot_path.is_file
            ):  # Ensure it's a file, not a directory
                self.logger.error(
                    f"LKGC snapshot path {snapshot_path} is a directory, not a file."
                )
                return {
                    "status": "ERROR",
                    "message": "LKGC snapshot path is a directory, not a file.",
                    "error_type": "IS_A_DIRECTORY",
                }

            self.logger.warning("--- CATASTROPHIC ROLLBACK INITIATED ---")
            self.logger.warning(f"Wiping live code directory: {live_code_dir}")

            if await asyncio.to_thread(live_code_dir.exists):
                await asyncio.to_thread(shutil.rmtree, live_code_dir)

            await asyncio.to_thread(live_code_dir.mkdir, parents=True, exist_ok=True)

            self.logger.info(f"Unpacking snapshot {snapshot_path} to {live_code_dir}")
            await asyncio.to_thread(shutil.unpack_archive, snapshot_path, live_code_dir)

            self.logger.info(
                f"LKGC Restore complete. System reset to snapshot state from {snapshot_path}."
            )
            return {
                "status": "SUCCESS",
                "message": f"System restored from {snapshot_path}",
                "error_type": "NONE",
            }  # Added error_type

        except FileNotFoundError as e:
            self.logger.critical(f"LKGC restore failed: {e}", exc_info=True)
            return {
                "status": "ERROR",
                "message": f"LKGC restore failed: {e}",
                "error_type": "FILE_NOT_FOUND",
            }
        except PermissionError as e:
            self.logger.critical(f"LKGC restore failed: {e}", exc_info=True)
            return {
                "status": "ERROR",
                "message": f"LKGC restore failed: {e}",
                "error_type": "PERMISSION_DENIED",
            }
        except shutil.Error as e:
            self.logger.critical(f"LKGC restore failed: {e}", exc_info=True)
            return {
                "status": "ERROR",
                "message": f"LKGC restore failed: {e}",
                "error_type": "SHUTIL_ERROR",
            }
        except Exception as e:
            self.logger.critical(f"Catastrophic restore failed: {e}", exc_info=True)
            return {
                "status": "ERROR",
                "message": f"LKGC restore failed: {e}",
                "error_type": "UNEXPECTED_ERROR",
            }

    async def _perform_atomic_swap(self) -> Dict[str, Any]:
        """
        Performs an atomic blue-green deployment by swapping directories.
        """
        app_root = self.kernel_dir.parent
        live_code_dir = app_root / "khora_rsi_c_working"
        staging_code_dir = self.atomic_swap_staging_dir
        old_code_dir = app_root / "khora_rsi_c_working_old"

        self.logger.info(
            f"[{self.name}] Initiating atomic code swap (Blue-Green Deployment)..."
        )
        self.logger.info(f"  Live: {live_code_dir}")
        self.logger.info(f"  Staging (for swap): {staging_code_dir}")

        try:
            if (
                not await asyncio.to_thread(staging_code_dir.exists)
                or not await asyncio.to_thread(staging_code_dir.is_dir)
                or not list(await asyncio.to_thread(staging_code_dir.iterdir))
            ):
                raise FileNotFoundError(
                    f"Staging directory '{staging_code_dir}' is non-existent, not a directory, or empty. Cannot perform swap."
                )

            if await asyncio.to_thread(live_code_dir.exists):
                if await asyncio.to_thread(old_code_dir.exists):
                    await asyncio.to_thread(shutil.rmtree, old_code_dir)
                    self.logger.warning(
                        f"[{self.name}] Cleaned up residual old code directory: {old_code_dir}"
                    )
                await asyncio.to_thread(
                    shutil.move, str(live_code_dir), str(old_code_dir)
                )
                self.logger.info(
                    f"[{self.name}] Moved live code to temporary: {old_code_dir}"
                )
            else:
                self.logger.warning(
                    f"[{self.name}] Live code directory '{live_code_dir}' does not exist. Proceeding with direct move of staging."
                )

            await asyncio.to_thread(
                shutil.move, str(staging_code_dir), str(live_code_dir)
            )
            self.logger.info(
                f"[{self.name}] Moved staged code to live: {live_code_dir}"
            )

            self.logger.info(f"[{self.name}] Atomic swap complete. New code is live.")
            return {
                "status": "SUCCESS",
                "message": "Atomic code swap completed successfully.",
                "error_type": "NONE",
            }  # Added error_type

        except FileNotFoundError as e:
            self.logger.critical(
                f"[{self.name}] Atomic code swap FAILED: {e}", exc_info=True
            )
            return {
                "status": "ERROR",
                "message": f"Atomic code swap failed: {e}",
                "error_type": "FILE_NOT_FOUND",
            }
        except PermissionError as e:
            self.logger.critical(
                f"[{self.name}] Atomic code swap FAILED: {e}", exc_info=True
            )
            return {
                "status": "ERROR",
                "message": f"Atomic code swap failed: {e}",
                "error_type": "PERMISSION_DENIED",
            }
        except shutil.Error as e:
            self.logger.critical(
                f"[{self.name}] Atomic code swap FAILED: {e}", exc_info=True
            )
            return {
                "status": "ERROR",
                "message": f"Atomic code swap failed: {e}",
                "error_type": "SHUTIL_ERROR",
            }
        except Exception as e:
            self.logger.critical(
                f"[{self.name}] Atomic code swap FAILED: {e}", exc_info=True
            )
            try:
                if await asyncio.to_thread(
                    old_code_dir.exists
                ) and not await asyncio.to_thread(live_code_dir.exists):
                    await asyncio.to_thread(
                        shutil.move, str(old_code_dir), str(live_code_dir)
                    )
                    self.logger.warning(
                        f"[{self.name}] Attempted rollback of atomic swap due to failure. Old code restored."
                    )
            except Exception as rollback_e:
                self.logger.critical(
                    f"[{self.name}] Rollback of atomic swap also FAILED: {rollback_e}. System may be in an unstable state!"
                )
            return {
                "status": "ERROR",
                "message": f"Atomic code swap failed: {e}",
                "error_type": "UNEXPECTED_ERROR",
            }

    async def _cleanup_old_codebase(self) -> Dict[str, Any]:
        """
        Removes the temporary 'old' codebase directory after a successful swap.
        """
        app_root = self.kernel_dir.parent
        old_code_dir = app_root / "khora_rsi_c_working_old"

        self.logger.info(
            f"[{self.name}] Cleaning up old codebase directory: {old_code_dir}"
        )
        try:
            if await asyncio.to_thread(old_code_dir.exists):
                await asyncio.to_thread(shutil.rmtree, old_code_dir)
                self.logger.info(
                    f"[{self.name}] Successfully removed old codebase directory."
                )
                return {
                    "status": "SUCCESS",
                    "message": "Old codebase directory cleaned up.",
                    "error_type": "NONE",
                }  # Added error_type
            else:
                self.logger.info(
                    f"[{self.name}] Old codebase directory '{old_code_dir}' does not exist. No cleanup needed."
                )
                return {
                    "status": "SUCCESS",
                    "message": "Old codebase directory not found, no cleanup performed.",
                    "error_type": "NONE",
                }  # Added error_type
        except FileNotFoundError as e:
            self.logger.error(
                f"[{self.name}] File not found during cleanup of old codebase: {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Failed to clean up old codebase: {e}",
                "error_type": "FILE_NOT_FOUND",
            }
        except PermissionError as e:
            self.logger.error(
                f"[{self.name}] Permission denied during cleanup of old codebase: {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Failed to clean up old codebase: {e}",
                "error_type": "PERMISSION_DENIED",
            }
        except shutil.Error as e:
            self.logger.error(
                f"[{self.name}] Shutil error during cleanup of old codebase: {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Failed to clean up old codebase: {e}",
                "error_type": "SHUTIL_ERROR",
            }
        except Exception as e:
            self.logger.error(
                f"[{self.name}] Failed to clean up old codebase directory: {e}",
                exc_info=True,
            )
            return {
                "status": "ERROR",
                "message": f"Failed to clean up old codebase: {e}",
                "error_type": "UNEXPECTED_ERROR",
            }
        
    async def _run_python_script(self, script_path_str: str) -> Dict[str, Any]:
        """
        Safely executes a Python script within the workshop directory and returns structured output.
        ARCHITECTURAL INTENT: This method is hardened to provide high-fidelity, machine-readable
        feedback. It separates stdout from stderr and provides a clear status, enabling robust
        diagnostics and journaling by the calling agent. It no longer performs file I/O on behalf
        of the script; its sole responsibility is execution and observation.
        """
        if not script_path_str or not isinstance(script_path_str, str):
            return {"status": "ERROR", "message": "Script path must be a non-empty string.", "error_type": "INVALID_ARGUMENT"}

        target_script_path = self._resolve_and_validate_path(
            script_path_str, "read", base_dir=self.workshop_dir
        )
        if not target_script_path:
            return {"status": "ERROR", "message": "Invalid or insecure script path for execution.", "error_type": "SECURITY_VIOLATION"}
        
        if not await asyncio.to_thread(target_script_path.is_file):
            return {"status": "ERROR", "message": f"Script path does not point to a file: '{target_script_path}'.", "error_type": "FILE_NOT_FOUND"}

        try:
            self.logger.info(f"[{self.name}] Executing Python script: {sys.executable} {target_script_path}")
            
            process = await asyncio.create_subprocess_exec(
                sys.executable, str(target_script_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.workshop_dir
            )

            stdout, stderr = await process.communicate()
            
            stdout_str = stdout.decode('utf-8', errors='ignore').strip()
            stderr_str = stderr.decode('utf-8', errors='ignore').strip()

            if process.returncode != 0:
                self.logger.error(f"Script '{target_script_path}' failed with exit code {process.returncode}. Stderr: {stderr_str}")
                return {
                    "status": "ERROR",
                    "message": "Script execution failed with a non-zero exit code.",
                    "error_type": "SCRIPT_EXECUTION_ERROR",
                    "exit_code": process.returncode,
                    "stdout": stdout_str,
                    "stderr": stderr_str
                }

            self.logger.info(f"Script '{target_script_path}' executed successfully.")
            return {
                "status": "SUCCESS",
                "message": "Script executed successfully.",
                "output": stdout_str,
                "stderr": stderr_str, # Include stderr even on success for warnings
                "error_type": "NONE"
            }

        except Exception as e:
            self.logger.error(f"[{self.name}] Failed to run script '{target_script_path}': {e}", exc_info=True)
            return {"status": "ERROR", "message": f"An unexpected error occurred during script execution: {e}", "error_type": "UNEXPECTED_ERROR"}