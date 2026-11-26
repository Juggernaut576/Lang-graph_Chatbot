# LangGraph Chatbot

A conversational chatbot built with Streamlit, LangGraph, and Groq. Conversations are checkpointed in the local SQLite database `chatbot.db` and can be reopened from the sidebar after restarting the app.

## Requirements

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- A Groq API key

## Setup

1. Clone the repository and enter its directory:

   ```powershell
   git clone https://github.com/Juggernaut576/Lang-graph_Chatbot.git
   cd Lang-graph_Chatbot
   ```

2. Install dependencies:

   ```powershell
   uv sync
   ```

3. Create a `.env` file in the project root and add your Groq API key:

   ```dotenv
   GROQ_API_KEY=your_groq_api_key
   ```

   The default model is `openai/gpt-oss-20b`. To select another model available to your Groq account, optionally set:

   ```dotenv
   GROQ_MODEL=openai/gpt-oss-20b
   ```

## Run

```powershell
uv run streamlit run app.py
```

Open the local URL printed by Streamlit in your browser.

## Project files

- `app.py` — Streamlit entry point for the SQLite-backed chat interface.
- `streamit_frontend_database.py` — Chat UI, conversation selection, and persisted history display.
- `langgraph_database_backend.py` — LangGraph chat workflow, Groq model configuration, and SQLite checkpoints.
- `pyproject.toml` / `uv.lock` — project dependencies and locked versions.

The API key is loaded from `.env`; do not commit that file. `chatbot.db` is created in the project directory and should be kept to preserve conversations.
