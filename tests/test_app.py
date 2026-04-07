"""Unit tests for model initialization and API key management in app.py.

Validates: Requirements 1.1, 1.2, 2.1, 2.2, 2.3
"""

import importlib
import sys
from unittest.mock import MagicMock, patch, call


class _SessionState(dict):
    """Dict subclass that also supports attribute-style access, mimicking
    Streamlit's session_state behaviour."""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)

    def __setattr__(self, name, value):
        self[name] = value

    def __delattr__(self, name):
        try:
            del self[name]
        except KeyError:
            raise AttributeError(name)


class _StopExecution(Exception):
    """Sentinel exception used to simulate st.stop()."""


def _run_app(env_vars=None):
    """Execute app.py in a controlled environment with all Streamlit/Gemini calls mocked.

    Args:
        env_vars: dict of environment variables to set (via os.getenv mock).
                  Defaults to {"GOOGLE_API_KEY": "test-api-key-123"}.

    Returns:
        A dict of mock objects used during execution for assertion.
    """
    if env_vars is None:
        env_vars = {"GOOGLE_API_KEY": "test-api-key-123"}

    # Create mocks
    mock_st = MagicMock()
    mock_st.session_state = _SessionState()
    mock_st.cache_resource = lambda f: f  # passthrough decorator
    mock_st.stop.side_effect = _StopExecution  # halt execution like real st.stop

    mock_genai = MagicMock()
    mock_load_dotenv = MagicMock()
    mock_model_instance = MagicMock()
    mock_genai.GenerativeModel.return_value = mock_model_instance

    # Build a google parent mock whose .generativeai is our mock_genai
    mock_google = MagicMock()
    mock_google.generativeai = mock_genai

    # Patch modules before importing app
    with patch.dict(sys.modules, {
        "streamlit": mock_st,
        "google.generativeai": mock_genai,
        "google": mock_google,
        "dotenv": MagicMock(load_dotenv=mock_load_dotenv),
    }):
        with patch("os.getenv", side_effect=lambda key, *args: env_vars.get(key)):
            # Remove cached app module so it re-executes
            if "app" in sys.modules:
                del sys.modules["app"]

            try:
                import app  # noqa: F811
            except _StopExecution:
                pass  # expected when API key is missing

    return {
        "st": mock_st,
        "genai": mock_genai,
        "load_dotenv": mock_load_dotenv,
        "model_instance": mock_model_instance,
    }


# ---------------------------------------------------------------------------
# Requirement 1.1 – Model uses gemini-2.5-flash
# ---------------------------------------------------------------------------

class TestModelInitialization:
    """Tests for Gemini model initialization (Requirements 1.1, 1.2)."""

    def test_load_model_calls_generative_model_with_correct_variant(self):
        """Validates: Requirement 1.1 – GenerativeModel is called with 'gemini-2.5-flash'."""
        mocks = _run_app()
        mocks["genai"].GenerativeModel.assert_called_once_with("gemini-2.5-flash")

    def test_load_model_is_decorated_with_cache_resource(self):
        """Validates: Requirement 1.2 – load_model uses @st.cache_resource decorator."""
        import ast
        import pathlib

        # Read with utf-8-sig to handle BOM if present
        source = pathlib.Path("app.py").read_text(encoding="utf-8-sig")
        tree = ast.parse(source)

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "load_model":
                decorator_names = []
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Attribute):
                        # e.g. st.cache_resource
                        if isinstance(dec.value, ast.Name):
                            decorator_names.append(
                                f"{dec.value.id}.{dec.attr}"
                            )
                    elif isinstance(dec, ast.Name):
                        decorator_names.append(dec.id)
                assert "st.cache_resource" in decorator_names, (
                    f"Expected @st.cache_resource on load_model, found: {decorator_names}"
                )
                return

        raise AssertionError("load_model function not found in app.py")


# ---------------------------------------------------------------------------
# Requirements 2.1, 2.2 – API key loading and configuration
# ---------------------------------------------------------------------------

class TestApiKeyManagement:
    """Tests for API key loading and Gemini configuration (Requirements 2.1, 2.2, 2.3)."""

    def test_load_dotenv_is_called(self):
        """Validates: Requirement 2.1 – load_dotenv() is called on startup."""
        mocks = _run_app()
        mocks["load_dotenv"].assert_called_once()

    def test_genai_configure_receives_api_key(self):
        """Validates: Requirement 2.2 – genai.configure is called with the API key."""
        mocks = _run_app({"GOOGLE_API_KEY": "my-secret-key"})
        mocks["genai"].configure.assert_called_once_with(api_key="my-secret-key")

    def test_missing_api_key_shows_error_and_stops(self):
        """Validates: Requirement 2.3 – missing key triggers st.error and st.stop."""
        mocks = _run_app({"GOOGLE_API_KEY": None})
        mock_st = mocks["st"]

        # st.error should have been called with a message about the missing key
        error_calls = [str(c) for c in mock_st.error.call_args_list]
        assert any("API key" in c or "api key" in c.lower() for c in error_calls), (
            f"Expected an error about missing API key, got: {error_calls}"
        )
        mock_st.stop.assert_called()

    def test_empty_api_key_shows_error_and_stops(self):
        """Validates: Requirement 2.3 – empty string key triggers st.error and st.stop."""
        mocks = _run_app({"GOOGLE_API_KEY": ""})
        mock_st = mocks["st"]

        error_calls = [str(c) for c in mock_st.error.call_args_list]
        assert any("API key" in c or "api key" in c.lower() for c in error_calls), (
            f"Expected an error about missing API key, got: {error_calls}"
        )
        mock_st.stop.assert_called()

    def test_missing_api_key_does_not_configure_genai(self):
        """Validates: Requirement 2.3 – genai.configure is NOT called when key is missing."""
        mocks = _run_app({"GOOGLE_API_KEY": None})
        mocks["genai"].configure.assert_not_called()

    def test_empty_api_key_does_not_configure_genai(self):
        """Validates: Requirement 2.3 – genai.configure is NOT called when key is empty."""
        mocks = _run_app({"GOOGLE_API_KEY": ""})
        mocks["genai"].configure.assert_not_called()


# ---------------------------------------------------------------------------
# Requirements 4.1, 4.2, 4.3, 4.4 – Chat history and session state
# ---------------------------------------------------------------------------

class TestChatHistoryAndSessionState:
    """Tests for session-based conversation history (Requirements 4.1, 4.2, 4.3, 4.4)."""

    def test_session_state_messages_initializes_as_empty_list(self):
        """Validates: Requirement 4.1 – messages initializes as [] when no prior state."""
        mock_st = MagicMock()
        mock_st.session_state = _SessionState()
        mock_st.cache_resource = lambda f: f
        mock_st.stop.side_effect = _StopExecution
        # No user input — simulates initial page load
        mock_st.chat_input.return_value = None

        mock_genai = MagicMock()
        mock_genai.GenerativeModel.return_value = MagicMock()

        mock_google = MagicMock()
        mock_google.generativeai = mock_genai

        with patch.dict(sys.modules, {
            "streamlit": mock_st,
            "google.generativeai": mock_genai,
            "google": mock_google,
            "dotenv": MagicMock(load_dotenv=MagicMock()),
        }):
            with patch("os.getenv", side_effect=lambda key, *a: {"GOOGLE_API_KEY": "k"}.get(key)):
                if "app" in sys.modules:
                    del sys.modules["app"]
                try:
                    import app  # noqa: F811
                except _StopExecution:
                    pass

        assert "messages" in mock_st.session_state
        assert mock_st.session_state.messages == []

    def test_user_message_appended_with_user_role(self):
        """Validates: Requirement 4.2 – user message appended with role 'user'."""
        mocks = _run_app()
        mock_st = mocks["st"]
        model = mocks["model_instance"]

        # chat_input returned a MagicMock (truthy) by default, so the user
        # message branch executed.  The prompt value is whatever chat_input
        # returned.  To get a deterministic string we need to re-run with a
        # controlled return value.

        # Re-run with explicit user input
        mock_st2 = MagicMock()
        mock_st2.session_state = _SessionState()
        mock_st2.cache_resource = lambda f: f
        mock_st2.stop.side_effect = _StopExecution
        mock_st2.chat_input.return_value = "Hello Gemini"

        mock_genai2 = MagicMock()
        mock_model2 = MagicMock()
        mock_genai2.GenerativeModel.return_value = mock_model2

        # Make generate_content return an empty iterable (no chunks)
        mock_model2.generate_content.return_value = []

        mock_google2 = MagicMock()
        mock_google2.generativeai = mock_genai2

        with patch.dict(sys.modules, {
            "streamlit": mock_st2,
            "google.generativeai": mock_genai2,
            "google": mock_google2,
            "dotenv": MagicMock(load_dotenv=MagicMock()),
        }):
            with patch("os.getenv", side_effect=lambda key, *a: {"GOOGLE_API_KEY": "k"}.get(key)):
                if "app" in sys.modules:
                    del sys.modules["app"]
                try:
                    import app  # noqa: F811
                except _StopExecution:
                    pass

        messages = mock_st2.session_state.messages
        user_msgs = [m for m in messages if m["role"] == "user"]
        assert len(user_msgs) == 1
        assert user_msgs[0] == {"role": "user", "content": "Hello Gemini"}

    def test_assistant_response_appended_with_assistant_role(self):
        """Validates: Requirement 4.3 – assistant response appended with role 'assistant'."""
        mock_st = MagicMock()
        mock_st.session_state = _SessionState()
        mock_st.cache_resource = lambda f: f
        mock_st.stop.side_effect = _StopExecution
        mock_st.chat_input.return_value = "Hi"

        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_genai.GenerativeModel.return_value = mock_model

        # Simulate streaming chunks
        chunk1 = MagicMock()
        chunk1.text = "Hello"
        chunk2 = MagicMock()
        chunk2.text = " there!"
        mock_model.generate_content.return_value = [chunk1, chunk2]

        mock_google = MagicMock()
        mock_google.generativeai = mock_genai

        with patch.dict(sys.modules, {
            "streamlit": mock_st,
            "google.generativeai": mock_genai,
            "google": mock_google,
            "dotenv": MagicMock(load_dotenv=MagicMock()),
        }):
            with patch("os.getenv", side_effect=lambda key, *a: {"GOOGLE_API_KEY": "k"}.get(key)):
                if "app" in sys.modules:
                    del sys.modules["app"]
                try:
                    import app  # noqa: F811
                except _StopExecution:
                    pass

        messages = mock_st.session_state.messages
        assistant_msgs = [m for m in messages if m["role"] == "assistant"]
        assert len(assistant_msgs) == 1
        assert assistant_msgs[0] == {"role": "assistant", "content": "Hello there!"}

    def test_history_messages_rendered_on_rerun(self):
        """Validates: Requirement 4.4 – all messages from history rendered via st.chat_message."""
        mock_st = MagicMock()
        mock_st.session_state = _SessionState()
        mock_st.cache_resource = lambda f: f
        mock_st.stop.side_effect = _StopExecution
        # No new user input on this rerun
        mock_st.chat_input.return_value = None

        # Pre-populate chat history (simulating a rerun with existing messages)
        mock_st.session_state.messages = [
            {"role": "user", "content": "What is Python?"},
            {"role": "assistant", "content": "Python is a programming language."},
            {"role": "user", "content": "Tell me more."},
        ]

        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_genai.GenerativeModel.return_value = mock_model

        mock_google = MagicMock()
        mock_google.generativeai = mock_genai

        with patch.dict(sys.modules, {
            "streamlit": mock_st,
            "google.generativeai": mock_genai,
            "google": mock_google,
            "dotenv": MagicMock(load_dotenv=MagicMock()),
        }):
            with patch("os.getenv", side_effect=lambda key, *a: {"GOOGLE_API_KEY": "k"}.get(key)):
                if "app" in sys.modules:
                    del sys.modules["app"]
                try:
                    import app  # noqa: F811
                except _StopExecution:
                    pass

        # Verify st.chat_message was called for each history message
        chat_message_calls = mock_st.chat_message.call_args_list
        roles_rendered = [c[0][0] for c in chat_message_calls]
        assert roles_rendered == ["user", "assistant", "user"]


# ---------------------------------------------------------------------------
# Requirements 6.1, 6.2, 6.3 – Streaming response display
# ---------------------------------------------------------------------------

class TestStreamingResponseDisplay:
    """Tests for streaming response display (Requirements 6.1, 6.2, 6.3)."""

    def _run_with_chunks(self, chunks_text):
        """Helper: run app with a user message and given chunk texts.

        Args:
            chunks_text: list of strings, each representing a chunk's .text value.

        Returns:
            (placeholder_mock, mock_st, mock_model) – the placeholder returned by
            st.empty(), the Streamlit mock, and the model mock.
        """
        mock_st = MagicMock()
        mock_st.session_state = _SessionState()
        mock_st.cache_resource = lambda f: f
        mock_st.stop.side_effect = _StopExecution
        mock_st.chat_input.return_value = "Tell me something"

        # Create a dedicated placeholder mock so we can inspect .markdown() calls
        placeholder_mock = MagicMock()
        mock_st.empty.return_value = placeholder_mock

        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_genai.GenerativeModel.return_value = mock_model

        # Build chunk objects
        chunks = []
        for text in chunks_text:
            chunk = MagicMock()
            chunk.text = text
            chunks.append(chunk)
        mock_model.generate_content.return_value = chunks

        mock_google = MagicMock()
        mock_google.generativeai = mock_genai

        with patch.dict(sys.modules, {
            "streamlit": mock_st,
            "google.generativeai": mock_genai,
            "google": mock_google,
            "dotenv": MagicMock(load_dotenv=MagicMock()),
        }):
            with patch("os.getenv", side_effect=lambda key, *a: {"GOOGLE_API_KEY": "k"}.get(key)):
                if "app" in sys.modules:
                    del sys.modules["app"]
                try:
                    import app  # noqa: F811
                except _StopExecution:
                    pass

        return placeholder_mock, mock_st, mock_model

    def test_generate_content_called_with_stream_true(self):
        """Validates: Requirement 6.1 – streaming mode is used for response generation."""
        _, _, mock_model = self._run_with_chunks(["Hello"])
        mock_model.generate_content.assert_called_once()
        _, kwargs = mock_model.generate_content.call_args
        assert kwargs.get("stream") is True, (
            "Expected generate_content to be called with stream=True"
        )

    def test_intermediate_renders_include_cursor(self):
        """Validates: Requirement 6.2 – intermediate markdown calls include '▌' cursor."""
        placeholder, _, _ = self._run_with_chunks(["Hello", " world"])

        md_calls = placeholder.markdown.call_args_list
        # There should be at least 3 calls: 2 intermediate + 1 final
        assert len(md_calls) >= 3, (
            f"Expected at least 3 markdown calls, got {len(md_calls)}"
        )

        # All calls except the last should include the cursor
        intermediate_calls = md_calls[:-1]
        for i, c in enumerate(intermediate_calls):
            text = c[0][0]
            assert "▌" in text, (
                f"Intermediate call {i} should include '▌' cursor, got: {text!r}"
            )

    def test_final_render_does_not_include_cursor(self):
        """Validates: Requirement 6.3 – final markdown call does not include '▌' cursor."""
        placeholder, _, _ = self._run_with_chunks(["Hello", " world"])

        md_calls = placeholder.markdown.call_args_list
        assert len(md_calls) >= 1, "Expected at least one markdown call"

        final_text = md_calls[-1][0][0]
        assert "▌" not in final_text, (
            f"Final render should not include '▌' cursor, got: {final_text!r}"
        )

    def test_intermediate_renders_accumulate_text(self):
        """Validates: Requirement 6.2 – each intermediate render shows accumulated text."""
        placeholder, _, _ = self._run_with_chunks(["Hello", " world", "!"])

        md_calls = placeholder.markdown.call_args_list
        intermediate_calls = md_calls[:-1]

        # Verify progressive accumulation (each intermediate call has cursor stripped)
        expected_accumulated = ["Hello", "Hello world", "Hello world!"]
        for i, c in enumerate(intermediate_calls):
            text = c[0][0]
            # Remove cursor to check accumulated content
            content = text.replace("▌", "")
            assert content == expected_accumulated[i], (
                f"Intermediate call {i}: expected {expected_accumulated[i]!r}, "
                f"got {content!r}"
            )

    def test_final_render_contains_full_response(self):
        """Validates: Requirement 6.3 – final render contains the complete response text."""
        placeholder, _, _ = self._run_with_chunks(["Hello", " world", "!"])

        md_calls = placeholder.markdown.call_args_list
        final_text = md_calls[-1][0][0]
        assert final_text == "Hello world!", (
            f"Final render should be 'Hello world!', got: {final_text!r}"
        )

    def test_single_chunk_streaming(self):
        """Validates: Requirements 6.2, 6.3 – works correctly with a single chunk."""
        placeholder, _, _ = self._run_with_chunks(["Only chunk"])

        md_calls = placeholder.markdown.call_args_list
        # Should have 2 calls: 1 intermediate with cursor + 1 final without
        assert len(md_calls) == 2, (
            f"Expected 2 markdown calls for single chunk, got {len(md_calls)}"
        )

        # First call: intermediate with cursor
        assert md_calls[0][0][0] == "Only chunk▌"
        # Second call: final without cursor
        assert md_calls[1][0][0] == "Only chunk"


# ---------------------------------------------------------------------------
# Requirements 7.1, 7.2 – Error handling during response generation
# ---------------------------------------------------------------------------

class TestErrorHandlingDuringGeneration:
    """Tests for error handling during response generation (Requirements 7.1, 7.2)."""

    def _run_with_error(self, exception):
        """Helper: run app with a user message where generate_content raises an exception.

        Args:
            exception: The exception instance that generate_content should raise.

        Returns:
            (placeholder_mock, mock_st) – the placeholder returned by
            st.empty() and the Streamlit mock.
        """
        mock_st = MagicMock()
        mock_st.session_state = _SessionState()
        mock_st.cache_resource = lambda f: f
        mock_st.stop.side_effect = _StopExecution
        mock_st.chat_input.return_value = "Hello Gemini"

        # Create a dedicated placeholder mock so we can inspect .markdown() calls
        placeholder_mock = MagicMock()
        mock_st.empty.return_value = placeholder_mock

        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_genai.GenerativeModel.return_value = mock_model

        # Make generate_content raise the given exception
        mock_model.generate_content.side_effect = exception

        mock_google = MagicMock()
        mock_google.generativeai = mock_genai

        with patch.dict(sys.modules, {
            "streamlit": mock_st,
            "google.generativeai": mock_genai,
            "google": mock_google,
            "dotenv": MagicMock(load_dotenv=MagicMock()),
        }):
            with patch("os.getenv", side_effect=lambda key, *a: {"GOOGLE_API_KEY": "k"}.get(key)):
                if "app" in sys.modules:
                    del sys.modules["app"]
                try:
                    import app  # noqa: F811
                except _StopExecution:
                    pass

        return placeholder_mock, mock_st

    def test_error_message_displayed_in_placeholder(self):
        """Validates: Requirement 7.1 – error message displayed with correct format."""
        placeholder, _ = self._run_with_error(RuntimeError("API quota exceeded"))

        # The placeholder should have been called with the formatted error message
        placeholder.markdown.assert_called_with(
            "Sorry, I encountered an error: API quota exceeded"
        )

    def test_error_message_stored_in_session_state(self):
        """Validates: Requirement 7.2 – error message stored in chat history."""
        _, mock_st = self._run_with_error(RuntimeError("API quota exceeded"))

        messages = mock_st.session_state.messages
        assistant_msgs = [m for m in messages if m["role"] == "assistant"]
        assert len(assistant_msgs) == 1
        assert assistant_msgs[0] == {
            "role": "assistant",
            "content": "Sorry, I encountered an error: API quota exceeded",
        }

    def test_user_message_still_stored_on_error(self):
        """Validates: Requirements 7.1, 7.2 – user message is preserved even when generation fails."""
        _, mock_st = self._run_with_error(RuntimeError("API quota exceeded"))

        messages = mock_st.session_state.messages
        user_msgs = [m for m in messages if m["role"] == "user"]
        assert len(user_msgs) == 1
        assert user_msgs[0] == {"role": "user", "content": "Hello Gemini"}

    def test_error_with_different_exception_type(self):
        """Validates: Requirement 7.1 – error format works with various exception types."""
        placeholder, mock_st = self._run_with_error(
            ConnectionError("Network unreachable")
        )

        placeholder.markdown.assert_called_with(
            "Sorry, I encountered an error: Network unreachable"
        )
        assistant_msgs = [
            m for m in mock_st.session_state.messages if m["role"] == "assistant"
        ]
        assert assistant_msgs[0]["content"] == (
            "Sorry, I encountered an error: Network unreachable"
        )


# ---------------------------------------------------------------------------
# Requirements 5.1, 5.2, 6.1 – Integration: full message round-trip
# ---------------------------------------------------------------------------

class TestIntegrationMessageRoundTrip:
    """Integration test covering the complete message flow.

    Validates: Requirements 5.1, 5.2, 6.1

    Verifies the full pipeline in a single test:
    input capture → user message stored → streaming display → final response
    stored in history.
    """

    def test_complete_message_flow(self):
        """Validates: Requirements 5.1, 5.2, 6.1 – end-to-end message round-trip.

        Steps verified:
        1. User submits "What is AI?" via chat_input
        2. User message is stored in session state with role "user"
        3. generate_content is called with the user's prompt and stream=True
        4. Streaming chunks are rendered with cursor in intermediate calls
        5. Final response is rendered without cursor
        6. Assistant response is stored in session state with role "assistant"
        7. Both messages exist in the correct order in session state
        """
        # -- Setup mocks --
        mock_st = MagicMock()
        mock_st.session_state = _SessionState()
        mock_st.cache_resource = lambda f: f
        mock_st.stop.side_effect = _StopExecution
        mock_st.chat_input.return_value = "What is AI?"

        # Dedicated placeholder mock to inspect .markdown() calls
        placeholder_mock = MagicMock()
        mock_st.empty.return_value = placeholder_mock

        mock_genai = MagicMock()
        mock_model = MagicMock()
        mock_genai.GenerativeModel.return_value = mock_model

        # Simulate streaming chunks from Gemini
        chunk1 = MagicMock()
        chunk1.text = "Artificial"
        chunk2 = MagicMock()
        chunk2.text = " Intelligence"
        chunk3 = MagicMock()
        chunk3.text = " is a field of computer science."
        mock_model.generate_content.return_value = [chunk1, chunk2, chunk3]

        mock_google = MagicMock()
        mock_google.generativeai = mock_genai

        # -- Execute app --
        with patch.dict(sys.modules, {
            "streamlit": mock_st,
            "google.generativeai": mock_genai,
            "google": mock_google,
            "dotenv": MagicMock(load_dotenv=MagicMock()),
        }):
            with patch("os.getenv", side_effect=lambda key, *a: {"GOOGLE_API_KEY": "test-key"}.get(key)):
                if "app" in sys.modules:
                    del sys.modules["app"]
                try:
                    import app  # noqa: F811
                except _StopExecution:
                    pass

        # -- Step 1 & 2: User message captured and stored --
        messages = mock_st.session_state.messages
        user_msgs = [m for m in messages if m["role"] == "user"]
        assert len(user_msgs) == 1, f"Expected 1 user message, got {len(user_msgs)}"
        assert user_msgs[0] == {"role": "user", "content": "What is AI?"}

        # -- Step 3: generate_content called with correct prompt and stream=True --
        mock_model.generate_content.assert_called_once()
        call_args, call_kwargs = mock_model.generate_content.call_args
        assert call_args[0] == "What is AI?", (
            f"Expected prompt 'What is AI?', got {call_args[0]!r}"
        )
        assert call_kwargs.get("stream") is True, (
            "Expected generate_content to be called with stream=True"
        )

        # -- Step 4: Intermediate renders include cursor --
        md_calls = placeholder_mock.markdown.call_args_list
        # 3 chunks → 3 intermediate calls (with cursor) + 1 final call (without)
        assert len(md_calls) == 4, (
            f"Expected 4 markdown calls (3 intermediate + 1 final), got {len(md_calls)}"
        )

        expected_full = "Artificial Intelligence is a field of computer science."

        intermediate_calls = md_calls[:-1]
        expected_intermediate = [
            "Artificial▌",
            "Artificial Intelligence▌",
            "Artificial Intelligence is a field of computer science.▌",
        ]
        for i, c in enumerate(intermediate_calls):
            text = c[0][0]
            assert text == expected_intermediate[i], (
                f"Intermediate call {i}: expected {expected_intermediate[i]!r}, got {text!r}"
            )
            assert "▌" in text, (
                f"Intermediate call {i} should include '▌' cursor"
            )

        # -- Step 5: Final render without cursor --
        final_text = md_calls[-1][0][0]
        assert final_text == expected_full, (
            f"Final render should be {expected_full!r}, got {final_text!r}"
        )
        assert "▌" not in final_text, (
            "Final render should not include '▌' cursor"
        )

        # -- Step 6: Assistant response stored --
        assistant_msgs = [m for m in messages if m["role"] == "assistant"]
        assert len(assistant_msgs) == 1, (
            f"Expected 1 assistant message, got {len(assistant_msgs)}"
        )
        assert assistant_msgs[0] == {
            "role": "assistant",
            "content": expected_full,
        }

        # -- Step 7: Both messages in correct order --
        assert len(messages) == 2, f"Expected 2 messages total, got {len(messages)}"
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "What is AI?"
        assert messages[1]["role"] == "assistant"
        assert messages[1]["content"] == expected_full


# ---------------------------------------------------------------------------
# Requirements 3.1, 3.2, 3.3 – Chat interface layout
# ---------------------------------------------------------------------------

class TestUILayoutElements:
    """Tests for UI layout configuration (Requirements 3.1, 3.2, 3.3)."""

    def test_title_is_set_correctly(self):
        """Validates: Requirement 3.1 – page title is '💬 Gemini Chatbot'."""
        mocks = _run_app()
        mocks["st"].title.assert_called_once_with("💬 Gemini Chatbot")

    def test_caption_is_set_correctly(self):
        """Validates: Requirement 3.2 – caption is '🚀 A Streamlit chatbot powered by Google Gemini'."""
        mocks = _run_app()
        mocks["st"].caption.assert_called_once_with(
            "🚀 A Streamlit chatbot powered by Google Gemini"
        )

    def test_chat_input_placeholder_is_set_correctly(self):
        """Validates: Requirement 3.3 – chat input placeholder is 'What would you like to know?'."""
        mocks = _run_app()
        mock_st = mocks["st"]
        mock_st.chat_input.assert_called()
        # chat_input may be called with the placeholder as a positional or keyword arg
        args, kwargs = mock_st.chat_input.call_args
        placeholder = args[0] if args else kwargs.get("placeholder")
        assert placeholder == "What would you like to know?", (
            f"Expected chat_input placeholder 'What would you like to know?', "
            f"got {placeholder!r}"
        )
