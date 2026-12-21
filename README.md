# LangGraph Chatbot

A local chat application built with Streamlit, LangGraph, and Groq. It streams model replies to the browser and saves conversation state in a local SQLite database so saved conversations can be reopened after restarting the app.

## What the app does

- Sends user prompts to a Groq-hosted chat model.
- Streams assistant output into the chat as it is generated.
- Keeps separate conversations, each identified by a LangGraph thread ID.
- Lists conversations in the sidebar and lets you switch between them or start a new one.
- Stores LangGraph checkpoints in `chatbot.db` and reloads saved message histories when the app starts.

## Requirements

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- A Groq API key with access to the configured model

## Setup

Clone the repository and enter the project directory:

```powershell
git clone https://github.com/Juggernaut576/Lang-graph_Chatbot.git
cd Lang-graph_Chatbot
```

Install the declared dependencies and create or update the project environment:

```powershell
uv sync
```

Create a `.env` file in the project root:

```dotenv
GROQ_API_KEY=your_groq_api_key
```

The backend defaults to the Groq model `openai/gpt-oss-20b`. To select another model that your Groq account can access, set `GROQ_MODEL` in `.env`:

```dotenv
GROQ_MODEL=openai/gpt-oss-20b
```

Keep the API key private. Do not commit `.env` or share it.
To enable the stock-price tool, also set `ALPHAVANTAGE_API_KEY` in `.env`.

## Run the application

From the project directory, start Streamlit:

```powershell
uv run streamlit run app.py
```

Open the local address printed in the terminal. Stop the server with `Ctrl+C`.

## Application flow

The application has three main layers:

1. **Entry point (`app.py`)** imports and calls `main()` from `streamit_frontend_database.py`.
2. **Streamlit interface (`streamit_frontend_database.py`)** manages the chat screen, the currently selected thread, the sidebar, and response streaming.
3. **LangGraph backend (`langgraph_database_backend.py`)** defines the chat state and graph, calls the Groq model, and persists graph checkpoints through SQLite.

When a browser session first runs the interface, it gets a UUID thread ID. The interface asks the backend for saved thread IDs and loads each thread's graph state to build the histories shown in the sidebar. Starting a new chat creates a new UUID and an empty in-memory display history; the new thread is written to SQLite when its first prompt is processed.

When a user submits a prompt, the interface:

1. Adds the user message to the selected conversation's Streamlit session history and displays it.
2. Sends a `HumanMessage` and the selected thread ID to `chatbot.stream()`.
3. Receives message chunks from LangGraph in `messages` stream mode and yields text content to Streamlit's `st.write_stream`.
4. Adds the completed assistant response to the displayed conversation history.

The thread ID is passed as `configurable.thread_id`. This is how LangGraph associates the prompt with the correct conversation checkpoint and supplies that thread's previous graph state on subsequent prompts. The graph's `messages` state uses LangGraph's `add_messages` reducer, which appends new messages to the existing thread state rather than replacing the conversation.

## SQLite persistence and conversation history

The backend opens `chatbot.db` next to `langgraph_database_backend.py`, independent of the shell's current working directory. It creates a LangGraph `SqliteSaver`, calls its setup method to initialize the checkpointer tables, and compiles the graph with that checkpointer.

The database stores **LangGraph checkpoints**, not a separate application-managed messages table. Each chat invocation saves graph state against its thread ID. On startup, `retrieve_all_threads()` enumerates the thread IDs in the checkpoints. `retrieve_thread_history(thread_id)` reads the thread's current graph state and converts human and AI messages into the simple `user`/`assistant` records used by the Streamlit interface. Other message types are omitted from the displayed history.

Streamlit session state is used for the currently displayed conversation list during a browser session. SQLite is the durable store: it allows the interface to repopulate that list after an app restart. Keep and back up `chatbot.db` if you want to preserve conversations. The database can contain private conversation content, so do not commit it to a public repository or share it unintentionally.

## Project structure

- `app.py` — Streamlit launch entry point.
- `streamit_frontend_database.py` — chat UI, per-session selection state, sidebar conversation controls, and streamed response display.
- `langgraph_database_backend.py` — Groq model configuration, LangGraph state and graph, SQLite checkpointer setup, thread enumeration, and history retrieval.
- `pyproject.toml` — Python version requirement and direct project dependencies.
- `uv.lock` — resolved dependency versions used by `uv sync`.
- `.env` — local Groq API configuration; create it locally and keep it private.
- `chatbot.db` — local SQLite checkpoint database, created in the project directory when the backend starts.

## Dependencies at a glance

The project uses Streamlit for the web interface, LangGraph and its SQLite checkpointer integration for graph execution and persistence, LangChain Core for message types, `langchain-groq` for Groq model access, and `python-dotenv` to load `.env` configuration.

## Troubleshooting

- **Missing or invalid API key:** confirm `.env` is in the project root and contains `GROQ_API_KEY` with a valid key.
- **Model access error:** check that the model named by `GROQ_MODEL` (or the default model) is available to your Groq account.
- **Conversations are missing:** confirm you are running the app from this project and that the expected `chatbot.db` file still exists next to `langgraph_database_backend.py`. If the database was deleted or moved, the prior checkpoints will not be available at the configured path.
- **Dependencies are unavailable:** run `uv sync` from the project directory, then start Streamlit with the command above.
