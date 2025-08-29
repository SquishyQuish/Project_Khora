# khora_rsi_c_working/kernel/tools/verify_integrity.py
import sys
import importlib.util
import logging
from pathlib import Path
import asyncio

# Configure a logger for this script
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def verify_codebase_integrity(codebase_path: Path) -> bool:
    """
    Performs a basic integrity check on the specified codebase path.
    This involves attempting to import core modules and instantiate key classes.

    Args:
        codebase_path (Path): The root path of the codebase to verify (e.g., /app/khora_rsi_c_working_next).

    Returns:
        bool: True if integrity checks pass, False otherwise.
    """
    logger.info(f"Initiating integrity verification for codebase at: {codebase_path}")

    if not codebase_path.is_dir():
        logger.error(
            f"Error: Codebase path '{codebase_path}' does not exist or is not a directory."
        )
        return False

    # Temporarily add the codebase path to sys.path to allow imports
    original_sys_path = list(sys.path)
    try:
        sys.path.insert(0, str(codebase_path))

        # List of critical modules to test for importability
        critical_modules = [
            "kernel.core.noetic_bus",
            "kernel.main",
            "kernel.orchestrator.rsi_orchestrator",
            "kernel.core.execution_agent",
            "kernel.agents.khora_persona_agent",
            # Add other critical modules as the system grows
        ]

        # List of critical classes to attempt instantiation (requires no args or mockable args)
        # We'll try to get their constructors without actually running them fully
        critical_classes = [
            ("kernel.core.noetic_bus", "NoeticBus"),
            ("kernel.core.execution_agent", "ExecutionAgent"),
            ("kernel.orchestrator.rsi_orchestrator", "RSIOrchestrator"),
            # Add other critical classes
        ]

        # --- Phase 1: Module Importability Check ---
        logger.info("Phase 1: Checking critical module importability...")
        for module_name in critical_modules:
            try:
                spec = importlib.util.find_spec(module_name)
                if spec is None:
                    logger.error(
                        f"Integrity Check FAILED: Module '{module_name}' not found."
                    )
                    return False
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)
                logger.info(f"Successfully imported: {module_name}")
            except Exception as e:
                logger.error(
                    f"Integrity Check FAILED: Could not import module '{module_name}'. Error: {e}",
                    exc_info=True,
                )
                return False

        # --- Phase 2: Basic Class Instantiation Check ---
        logger.info("Phase 2: Checking basic class instantiation...")

        # For instantiation, we need to mock dependencies like the bus
        class MockBus:
            def register(self, name, instance):
                pass

            async def send_request_and_wait(self, *args, **kwargs):
                logger.debug(
                    f"MockBus: send_request_and_wait called with {args}, {kwargs}"
                )
                return {"status": "SUCCESS", "message": "Mock response"}

            async def send_message(self, *args, **kwargs):
                logger.debug(f"MockBus: send_message called with {args}, {kwargs}")
                pass

            def start(self):
                pass

            async def stop(self):
                pass

        mock_bus = MockBus()
        mock_kernel_dir = codebase_path / "kernel"
        mock_workshop_dir = codebase_path / "workshop"

        for module_name, class_name in critical_classes:
            try:
                module = sys.modules.get(module_name)
                if module is None:
                    logger.error(
                        f"Integrity Check FAILED: Module '{module_name}' not loaded for class instantiation."
                    )
                    return False

                cls = getattr(module, class_name)

                # Attempt to instantiate with minimal, mocked arguments
                if class_name == "NoeticBus":
                    instance = cls()
                elif class_name == "ExecutionAgent":
                    instance = cls(
                        name="MockExecutionAgent",
                        bus=mock_bus,
                        kernel_dir=mock_kernel_dir,
                        workshop_dir=mock_workshop_dir,
                    )
                elif class_name == "RSIOrchestrator":
                    instance = cls(
                        name="MockRSIOrchestrator",
                        bus=mock_bus,
                        kernel_dir=mock_kernel_dir,
                        workshop_dir=mock_workshop_dir,
                    )
                else:
                    # For other classes, try to instantiate with no arguments or a mock bus
                    try:
                        instance = cls(
                            name=f"Mock{class_name}",
                            bus=mock_bus,
                            gene_id="MOCK_GENE_ID",
                        )  # Common BaseAgent pattern
                    except TypeError:
                        instance = cls()  # Try no-arg constructor

                logger.info(f"Successfully instantiated: {class_name}")
                # Clean up instance if it has a close method (e.g., EKGInteractionService)
                if hasattr(instance, "close") and asyncio.iscoroutinefunction(
                    instance.close
                ):
                    # Run the async close method in a temporary event loop
                    async def _close_instance():
                        await instance.close()

                    try:
                        asyncio.run(_close_instance())
                    except Exception as e:
                        logger.warning(
                            f"Error during mock instance cleanup for {class_name}: {e}"
                        )

            except Exception as e:
                logger.error(
                    f"Integrity Check FAILED: Could not instantiate class '{class_name}' from module '{module_name}'. Error: {e}",
                    exc_info=True,
                )
                return False

        logger.info("Integrity verification PASSED.")
        return True

    finally:
        # Restore original sys.path
        sys.path = original_sys_path
        # Clean up any modules loaded from the temporary path to prevent conflicts
        for module_name in critical_modules:
            if module_name in sys.modules:
                del sys.modules[module_name]


if __name__ == "__main__":
    # This script expects the path to the codebase to verify as a command-line argument.
    if len(sys.argv) < 2:
        logger.error("Usage: python verify_integrity.py <path_to_codebase_to_verify>")
        sys.exit(1)

    codebase_to_verify = Path(sys.argv[1]).resolve()

    if verify_codebase_integrity(codebase_to_verify):
        sys.exit(0)  # Success
    else:
        sys.exit(1)  # Failure
