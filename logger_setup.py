import logging
from pathlib import Path

SKIPPED = 25
PARTIAL = 26
logging.addLevelName(SKIPPED, "SKIPPED")
logging.addLevelName(PARTIAL, "PARTIAL")


def setup_logger(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("linkedin_converter")
    logger.setLevel(logging.DEBUG)

    if logger.handlers:
        logger.handlers.clear()

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    def make_handler(filename: str, level: int) -> logging.FileHandler:
        h = logging.FileHandler(log_dir / filename, encoding="utf-8")
        h.setLevel(level)
        h.setFormatter(fmt)
        return h

    logger.addHandler(make_handler("conversion-log.txt", logging.INFO))

    error_h = make_handler("error-log.txt", logging.ERROR)
    error_h.addFilter(lambda r: r.levelno >= logging.ERROR)
    logger.addHandler(error_h)

    skipped_h = make_handler("skipped-log.txt", SKIPPED)
    skipped_h.addFilter(lambda r: r.levelno == SKIPPED)
    logger.addHandler(skipped_h)

    partial_h = make_handler("partial-log.txt", PARTIAL)
    partial_h.addFilter(lambda r: r.levelno == PARTIAL)
    logger.addHandler(partial_h)

    return logger


def log_result(
    logger: logging.Logger,
    result_type: str,
    pdf_name: str,
    message: str = "",
) -> None:
    msg = f"{pdf_name} — {message}" if message else pdf_name
    if result_type == "success":
        logger.info(f"[SUCCESS] {msg}")
    elif result_type == "partial":
        logger.log(PARTIAL, f"[PARTIAL] {msg}")
    elif result_type == "skipped":
        logger.log(SKIPPED, f"[SKIPPED] {msg}")
    elif result_type == "failed":
        logger.error(f"[FAILED] {msg}")
    else:
        logger.info(f"[{result_type.upper()}] {msg}")
