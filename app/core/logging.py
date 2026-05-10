"""표준 로깅 설정 (uvicorn 로거 통합)."""
from logging.config import dictConfig

from app.core.config import get_settings


def setup_logging() -> None:
    level = get_settings().log_level.upper()

    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "default": {
                    "format": "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
                    "datefmt": "%Y-%m-%d %H:%M:%S",
                },
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                },
            },
            "loggers": {
                "": {"handlers": ["console"], "level": level},
                "uvicorn": {"level": level},
                "uvicorn.access": {"level": level},
                "uvicorn.error": {"level": level},
            },
        }
    )
