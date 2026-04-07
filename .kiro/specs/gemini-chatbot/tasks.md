# Implementation Plan: Gemini Chatbot

## Overview

The main application (`app.py`) already exists with core functionality. This plan focuses on adding missing error handling (API key validation), refactoring for testability, and building out the test suite as defined in the design document. Each task builds incrementally on the previous one.

## Tasks

- [x] 1. Add API key validation and improve error handling
  - [x] 1.1 Add API key validation before Gemini API configuration
    - Check if `GOOGLE_API_KEY` is missing or empty after `load_dotenv()`
    - Display an informative error using `st.error()` and stop execution with `st.stop()` when the key is absent
    - Move `genai.configure(...)` to only execute when a valid key is present
    - _Requirements: 2.3_

  - [x] 1.2 Add error handling for model initialization failure
    - Wrap the `load_model()` call in a try/except block
    - Display a descriptive error message to the user if `GenerativeModel` instantiation fails
    - _Requirements: 1.3_

- [x] 2. Checkpoint - Verify application behavior
  - Ensure the app still runs correctly with `streamlit run app.py`, ask the user if questions arise.

- [x] 3. Set up test infrastructure and write unit tests
  - [x] 3.1 Create test directory and install test dependencies
    - Create `tests/` directory with `__init__.py`
    - Add `pytest` to `requirements.txt` (or a separate `requirements-dev.txt`)
    - Create `tests/test_requirements.py` with smoke tests that parse `requirements.txt` and verify `streamlit>=1.31.0`, `google-generativeai>=0.8.0`, and `python-dotenv>=1.0.0` are declared
    - _Requirements: 8.1, 8.2, 8.3_

  - [x] 3.2 Write unit tests for model initialization and API key management
    - Test that `load_model()` calls `GenerativeModel` with `'gemini-2.5-flash'`
    - Test that `load_model` is decorated with `@st.cache_resource`
    - Test that `load_dotenv()` is called and `genai.configure` receives the API key from the environment
    - Test that a missing/empty API key triggers an error display and prevents chat usage
    - _Requirements: 1.1, 1.2, 2.1, 2.2, 2.3_

  - [x] 3.3 Write unit tests for chat history and session state
    - Test that `st.session_state.messages` initializes as an empty list when no prior state exists
    - Test that a user message is appended with role `"user"` after submission
    - Test that an assistant response is appended with role `"assistant"` after generation
    - Test that all messages from history are rendered via `st.chat_message` on rerun
    - _Requirements: 4.1, 4.2, 4.3, 4.4_

  - [x] 3.4 Write unit tests for streaming response display
    - Mock a chunked response from `generate_content(stream=True)`
    - Verify intermediate renders include the `"▌"` cursor character
    - Verify the final render does not include the `"▌"` cursor character
    - _Requirements: 6.1, 6.2, 6.3_

  - [x] 3.5 Write unit tests for error handling during response generation
    - Mock an exception from `generate_content`, verify the error message format `"Sorry, I encountered an error: {details}"`
    - Verify the error message is stored in `st.session_state.messages`
    - _Requirements: 7.1, 7.2_

- [x] 4. Checkpoint - Run full test suite
  - Ensure all tests pass with `pytest tests/`, ask the user if questions arise.

- [x] 5. Write integration test for full message round-trip
  - [x] 5.1 Write integration test covering the complete message flow
    - Submit a user message, mock a streaming Gemini response, and verify the full pipeline: input capture → user message stored → streaming display → final response stored in history
    - Use `unittest.mock` to mock the Gemini SDK; optionally use `streamlit.testing.AppTest` if available
    - _Requirements: 5.1, 5.2, 6.1_

- [x] 6. Write unit tests for UI layout elements
  - [x] 6.1 Write tests verifying UI configuration
    - Verify `st.title` is called with `"💬 Gemini Chatbot"`
    - Verify `st.caption` is called with `"🚀 A Streamlit chatbot powered by Google Gemini"`
    - Verify `st.chat_input` is called with placeholder `"What would you like to know?"`
    - _Requirements: 3.1, 3.2, 3.3_

- [x] 7. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass with `pytest tests/`, ask the user if questions arise.

## Notes

- The existing `app.py` already implements most core functionality; tasks focus on hardening and testing
- All tests use `pytest` with `unittest.mock` for mocking Streamlit and Gemini SDK calls
- No property-based tests are included as the design explicitly determined PBT is not applicable for this thin UI layer
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation throughout implementation
