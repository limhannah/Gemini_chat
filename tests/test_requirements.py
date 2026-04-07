"""Smoke tests that verify required dependencies are declared in requirements.txt.

Validates: Requirements 8.1, 8.2, 8.3
"""

import pathlib

REQUIREMENTS_FILE = pathlib.Path(__file__).resolve().parent.parent / "requirements.txt"


def _parse_requirements():
    """Read requirements.txt and return its contents as a string."""
    return REQUIREMENTS_FILE.read_text()


def test_requirements_file_exists():
    """requirements.txt must exist at the project root."""
    assert REQUIREMENTS_FILE.exists(), "requirements.txt not found at project root"


def test_streamlit_dependency_declared():
    """Validates: Requirement 8.1 – streamlit>=1.31.0 is declared."""
    contents = _parse_requirements()
    assert "streamlit>=1.31.0" in contents, (
        "streamlit>=1.31.0 not found in requirements.txt"
    )


def test_google_generativeai_dependency_declared():
    """Validates: Requirement 8.2 – google-generativeai>=0.8.0 is declared."""
    contents = _parse_requirements()
    assert "google-generativeai>=0.8.0" in contents, (
        "google-generativeai>=0.8.0 not found in requirements.txt"
    )


def test_python_dotenv_dependency_declared():
    """Validates: Requirement 8.3 – python-dotenv>=1.0.0 is declared."""
    contents = _parse_requirements()
    assert "python-dotenv>=1.0.0" in contents, (
        "python-dotenv>=1.0.0 not found in requirements.txt"
    )
