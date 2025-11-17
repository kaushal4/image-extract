"""Configuration file for the restaurant image extraction system."""

import os
from pathlib import Path

# Load environment variables from .env file if it exists
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv not installed, will use system environment variables

# API Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_FLASH_LITE_MODEL = "gemini-2.5-flash-lite"
GEMINI_FLASH_LITE_PREVIEW_MODEL = "gemini-2.5-flash-lite-preview-09-2025"

# Rate Limiting Configuration
RATE_LIMIT_CALLS_PER_MINUTE = 15

# Folder Paths
BASE_DIR = Path(__file__).parent
TEMP_FOLDER = BASE_DIR / "temp"
VALID_IMAGES_FOLDER = BASE_DIR / "valid_images"
OUTPUT_CSV = BASE_DIR / "output.csv"

# Image Download Configuration
MAX_IMAGES_TO_DOWNLOAD = 6
IMAGES_PER_MODEL = 3

# Create folders if they don't exist
TEMP_FOLDER.mkdir(exist_ok=True)
VALID_IMAGES_FOLDER.mkdir(exist_ok=True)

