"""
services/ocr_engine.py
======================
Shared, thread-safe lazy-loaded RapidOCR singleton.
Prevents duplicate ONNXRuntime model loading across universal_input_service and resume_parser.
"""

import logging
import threading
from typing import Optional, Any

logger = logging.getLogger(__name__)

_ocr_lock = threading.Lock()
_ocr_instance: Optional[Any] = None
_ocr_init_attempted: bool = False
_ocr_error: Optional[str] = None


def get_ocr_engine() -> Optional[Any]:
    """Returns a shared RapidOCR instance, initializing lazily on first call."""
    global _ocr_instance, _ocr_init_attempted, _ocr_error

    if _ocr_init_attempted:
        return _ocr_instance

    with _ocr_lock:
        if _ocr_init_attempted:
            return _ocr_instance
        _ocr_init_attempted = True
        try:
            from rapidocr_onnxruntime import RapidOCR
            _ocr_instance = RapidOCR()
        except Exception as exc:
            _ocr_error = str(exc)
            logger.warning("RapidOCR initialization failed: %s", exc)
            _ocr_instance = None

    return _ocr_instance


def is_ocr_available() -> bool:
    """Checks whether RapidOCR is available (initializes lazily if needed)."""
    return get_ocr_engine() is not None


def get_ocr_error() -> Optional[str]:
    """Returns the initialization error message if RapidOCR failed to load."""
    return _ocr_error
