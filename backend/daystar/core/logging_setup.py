"""Logging configuration for the daystar CLIs.

Library modules use ``logging.getLogger(__name__)`` and never configure
handlers. Entry points (the assembler and importer CLIs) call
``configure_logging()`` once at startup to set the root level and format.
"""

import logging

from daystar.config import settings


def configure_logging(verbose: bool = False) -> None:
    """Configure root logging for a CLI run.

    Level is DEBUG when ``verbose`` is set (``--verbose``) or ``DEBUG=true`` in
    the environment, otherwise INFO. Output goes to stderr, leaving stdout for
    the program's actual reports (``--summary`` / ``--dry-run`` previews).
    """
    level = logging.DEBUG if (verbose or settings.DEBUG) else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(levelname)-7s %(name)s: %(message)s",
        force=True,
    )

    # Keep third-party HTTP chatter out of our debug output.
    logging.getLogger("urllib3").setLevel(logging.WARNING)
