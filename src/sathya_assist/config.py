"""
Configuration constants, paths, and patterns for Sathya Assist.
"""

import os
from pathlib import Path

# Base Paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
CHUNKS_DIR = DATA_DIR / "chunks"
METADATA_DIR = DATA_DIR / "metadata"
DOCS_DIR = PROJECT_ROOT / "docs"

# NVIDIA NIM OpenAI-compatible defaults
DEFAULT_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_NVIDIA_MODEL = "nvidia/nemotron-3.5-bolt-e4b"


def get_active_llm_provider() -> str:
    """Returns the active LLM provider name based on environment configuration."""
    if os.getenv("AZURE_OPENAI_API_KEY") and os.getenv("AZURE_OPENAI_ENDPOINT"):
        return "azure_openai"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    if os.getenv("NVIDIA_API_KEY"):
        return "nvidia"
    if os.getenv("OLLAMA_MODEL"):
        return "ollama"
    return "deterministic"

# Category mappings
CATEGORIES = [
    "academics",
    "exams",
    "hostels",
    "placements",
    "fees",
    "clubs"
]

# Boilerplate patterns for Sathyabama circulars
BOILERPLATE_PATTERNS = [
    r"(?i)sathyabama\s+institute\s+of\s+science\s+and\s+technology",
    r"(?i)\(deemed\s+to\s+be\s+university\)",
    r"(?i)category\s*-\s*1\s+university\s+by\s+ugc",
    r"(?i)accredited\s+with\s+['\"]?a\+{1,2}['\"]?\s+grade\s+by\s+naac",
    r"(?i)jeppiaar\s+nagar,\s*rajiv\s+gandhi\s+salai,\s*chennai\s*-\s*600\s*119",
    r"(?i)tamil\s*nadu,\s*india\.?\s*www\.sathyabama\.ac\.in",
    r"(?i)page\s+\d+\s+of\s+\d+",
    r"(?i)page\s+\d+",
    r"^[-=_*~]{3,}$",
]

# PII Patterns for redaction
PII_REGISTER_NUMBER_PATTERN = r"(?<!0[1-9]\d[\- ])(?<!0[1-9]\d{2}[\- ])\b[34]\d{7}\b"
PII_PHONE_PATTERN = r"(?<!\d)(?:(?:\+?91[\-\s]?)|0)?[6-9]\d{9}\b"
PII_STUDENT_EMAIL_PATTERN = r"(?i)\b[34]\d{7}@sathyabama\.ac\.in\b"
PII_GENERIC_PERSONAL_EMAIL = r"(?i)\b[A-Za-z0-9._%+-]+@(?!(?:sathyabama\.ac\.in|microsoft\.com)\b(?![.-]+[A-Za-z0-9]))[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
