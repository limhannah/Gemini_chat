# Design Document: Gemini Chatbot

## Overview

The Gemini Chatbot is a single-page Streamlit application (`app.py`) that provides a conversational AI interface powered by Google's Gemini 2.5 Flash model. The application follows a straightforward request-response pattern: the user types a message, the app sends it to the Gemini API, and the response streams back token-by-token into the chat interface. Conversation history is maintained in Streamlit's session state for the duration of the browser session.

The design prioritizes simplicity — a single Python file with no custom backend, no database, and no authentication layer beyond the API key. Streamlit handles the web server, UI rendering, and session management.

## Architecture

The application uses a single-file architecture with three logical layers:

```mermaid
graph TD
    A[User Browser] -->|HTTP/WebSocket| B[Streamlit Runtime]
    B --> C[app.py]
    C --> D[Configuration Layer]
    C --> E[UI Layer]
    C --> F[API Layer]
    D -->|load_dotenv| G[.env File]
    F -->|google.generativeai| H[Gemini API]
    E -->|st.session_state| I[Session State]
```

### Layers

1. **Configuration Layer**: Loads the API key from `.env` via `python-dotenv` and configures the `google.generativeai` SDK. The Gemini model is cached using `st.cache_resource` to avoid re-initialization on Streamlit reruns.

2. **UI Layer**: Uses Streamlit's chat components (`st.chat_message`, `st.chat_input`, `st.empty`) to render the conversation. On each rerun, the full chat history is replayed from session state.

3. **API Layer**: Sends user prompts to the Gemini model using `generate_content(prompt, stream=True)` and iterates over response chunks to produce a streaming display.

### Data Flow

```mermaid
sequenceDiagram
    participant User
    participant Streamlit
    participant SessionState
    participant GeminiAPI

    User->>Streamlit: Types message & presses Enter
    Streamlit->>SessionState: Append user message
    Streamlit->>User: Render user chat bubble
    Streamlit->>GeminiAPI: generate_content(prompt, stream=True)
    loop For each chunk
        GeminiAPI-->>Streamlit: chunk.text
        Streamlit->>User: Update placeholder with accumulated text + ▌
    end
    Streamlit->>User: Render final response (no cursor)
    Streamlit->>SessionState: Append assistant message
```

## Components and Interfaces

### 1. Configuration & Initialization

| Component | Responsibility |
|---|---|
| `load_dotenv()` | Loads `GOOGLE_API_KEY` from `.env` into `os.environ` |
| `genai.configure(api_key=...)` | Authenticates the SDK with the Gemini API |
| `load_model()` | Returns a cached `GenerativeModel('gemini-2.5-flash')` instance |

**Interface**: `load_model() -> genai.GenerativeModel`
- Decorated with `@st.cache_resource` so the model object is created once and reused across reruns.

### 2. Chat History Manager (Session State)

| Component | Responsibility |
|---|---|
| `st.session_state.messages` | List of `{"role": str, "content": str}` dicts |
| History replay loop | Iterates `messages` and renders each via `st.chat_message` |

**Interface**: Messages list follows the schema `List[{"role": "user" | "assistant", "content": str}]`.

### 3. Message Processing Pipeline

| Step | Component | Description |
|---|---|---|
| 1 | `st.chat_input` | Captures user text input |
| 2 | `st.session_state.messages.append(...)` | Stores user message |
| 3 | `model.generate_content(prompt, stream=True)` | Sends prompt to Gemini |
| 4 | `st.empty()` + chunk iteration | Streams response into placeholder |
| 5 | `st.session_state.messages.append(...)` | Stores assistant response |

### 4. Error Handler

Wraps the `generate_content` call in a try/except block. On failure, the error message is displayed in the assistant bubble and persisted to chat history.

## Data Models

### Message Object

```python
{
    "role": str,      # "user" or "assistant"
    "content": str    # The message text or error message
}
```

### Session State Schema

| Key | Type | Default | Description |
|---|---|---|---|
| `messages` | `List[dict]` | `[]` | Ordered list of Message objects representing the conversation |

### Environment Configuration

| Variable | Source | Required | Description |
|---|---|---|---|
| `GOOGLE_API_KEY` | `.env` file | Yes | API key for authenticating with Google Gemini |


## Error Handling

### Error Scenarios and Responses

| Scenario | Detection | User-Facing Behavior | State Impact |
|---|---|---|---|
| Missing/empty API key | `os.getenv("GOOGLE_API_KEY")` returns `None` or `""` | Should display an informative error message preventing chat usage | No messages added to history |
| Model initialization failure | Exception raised in `load_model()` | Should display a descriptive error message | Model remains uncached; subsequent reruns will retry |
| API call failure (network, quota, invalid key) | Exception in `generate_content()` | Displays `"Sorry, I encountered an error: {exception}"` in assistant bubble | Error message stored in Chat_History |
| Empty/malformed streaming chunks | `chunk.text` is `None` or empty | Skipped silently via `if chunk.text:` guard | No impact — only non-empty chunks are accumulated |

### Current Error Handling Flow

```mermaid
graph TD
    A[User sends message] --> B[Call generate_content]
    B -->|Success| C[Stream chunks to placeholder]
    B -->|Exception| D[Format error message]
    D --> E[Display in assistant bubble]
    E --> F[Store error in Chat_History]
    C --> G[Display final response]
    G --> F2[Store response in Chat_History]
```

### Design Decisions

1. **Catch-all exception handler**: The current `except Exception as e` pattern is intentionally broad to ensure the UI never crashes from an unhandled API error. This is appropriate for a user-facing chatbot where graceful degradation is preferred over precise error typing.

2. **Error persistence**: Error messages are stored in Chat_History so users can see what went wrong on page reruns. This avoids confusion where an error disappears after a Streamlit rerun.

3. **No retry logic**: The current design does not retry failed API calls. This keeps the implementation simple and avoids compounding costs from repeated API calls on persistent failures (e.g., invalid key, quota exhaustion).

## Testing Strategy

### Why Property-Based Testing Does Not Apply

This application is a thin Streamlit UI layer over the Google Gemini API. The internal logic consists of:
- Simple list appends for chat history
- String concatenation for streaming accumulation
- Static UI configuration (titles, captions, placeholders)
- Direct pass-through of user input to an external API

None of these operations have meaningful input variation that would benefit from 100+ randomized iterations. The code contains no parsers, serializers, data transformations, or algorithmic logic. PBT is not appropriate here.

### Recommended Test Approach

**Unit Tests (example-based, using `pytest` with `unittest.mock`)**:

| Test | Validates | Approach |
|---|---|---|
| Model uses correct variant | Req 1.1 | Assert `GenerativeModel` called with `'gemini-2.5-flash'` |
| Model is cached | Req 1.2 | Verify `load_model` has `@st.cache_resource` decorator |
| API key loaded from env | Req 2.1, 2.2 | Mock `load_dotenv`, verify `genai.configure` receives key |
| Missing API key shows error | Req 2.3 | Set env var to None, verify error display |
| UI elements rendered | Req 3.1, 3.2, 3.3 | Mock Streamlit calls, verify correct arguments |
| Session state initialized | Req 4.1 | Start with empty session, verify `messages` is `[]` |
| User message stored | Req 4.2 | Submit message, check `messages` list |
| Assistant message stored | Req 4.3 | Mock response, check `messages` list |
| History replayed on rerun | Req 4.4 | Pre-populate messages, verify render calls |
| Streaming cursor shown | Req 6.2 | Mock chunked response, verify `"▌"` in intermediate renders |
| Streaming cursor removed | Req 6.3 | Verify final render has no `"▌"` |
| Error displayed in bubble | Req 7.1 | Mock exception, verify error format |
| Error persisted to history | Req 7.2 | Mock exception, check `messages` list |

**Smoke Tests**:

| Test | Validates | Approach |
|---|---|---|
| Dependencies declared | Req 8.1, 8.2, 8.3 | Parse `requirements.txt`, verify all three packages present |
| Model initialization | Req 1.1 | Verify `GenerativeModel` instantiation succeeds (with mocked API) |

**Integration Tests (with mocked Gemini API)**:

| Test | Validates | Approach |
|---|---|---|
| Full message round-trip | Req 5.1, 5.2, 6.1 | Submit message, mock streaming response, verify full flow from input to stored history |

### Test Framework

- **pytest** for test execution
- **unittest.mock** for mocking Streamlit and Gemini SDK calls
- **streamlit.testing** (AppTest) if available in the installed Streamlit version for higher-fidelity UI testing

### Test Organization

```
tests/
├── test_app.py          # Unit and integration tests for app.py
└── test_requirements.py # Smoke tests for dependency declarations
```
