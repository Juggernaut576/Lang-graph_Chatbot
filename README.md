# LangGraph Chatbot

A local, tool-enabled chatbot built with Streamlit, LangGraph, LangChain, and Groq. The app streams assistant responses, supports web search, arithmetic, and stock quotes, and saves conversations in a local SQLite checkpoint database.

## Features

- **Groq chat model:** uses `GROQ_MODEL`, defaulting to `openai/gpt-oss-20b`.
- **Tool calling:** LangGraph routes model-requested tools through a `ToolNode` and returns results to the model for a final answer.
- **Local MCP servers:** web search and calculator/stock tools run in two local stdio MCP server processes, accessed through LangChain's `MultiServerMCPClient`.
- **Web search:** searches current information through the DDGS search integration, configured with Bing, Yahoo, and Brave backends.
- **Calculator:** supports addition, subtraction, multiplication, and division.
- **Stock quotes:** fetches Alpha Vantage global quotes when `ALPHAVANTAGE_API_KEY` is configured.
- **Async streaming chat:** runs model requests, graph/tool execution, and SQLite checkpoint operations asynchronously, displaying assistant text as it arrives.
- **Execution status:** a status container shows when the assistant is replying directly, which tool is running, and which tools were used when the response completes.
- **Conversation management:** start chats, switch between saved conversations, and delete conversations from the sidebar.
- **Persistence:** LangGraph stores thread checkpoints in `chatbot.db`, allowing conversations to be restored after restarting the app.
- **Readable responses:** the assistant is instructed to summarize tool results and avoid LaTeX for simple arithmetic; the UI also normalizes a common malformed currency-equation format.
- **Auto-follow:** the chat follows new output while the reader is near the bottom and stops following if they scroll up.

## Requirements

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- A Groq API key
- An Alpha Vantage API key only if you want to use stock quotes
- Internet access for Groq requests and web search

## Setup

Clone the repository and enter its directory:

```powershell
git clone https://github.com/Juggernaut576/Lang-graph_Chatbot.git
cd Lang-graph_Chatbot
```

Install the dependencies and create the project virtual environment:

```powershell
uv sync
```

Create a `.env` file in the project root. Add your Groq key; the other settings are optional:

```dotenv
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b
ALPHAVANTAGE_API_KEY=your_alpha_vantage_api_key
GITHUB_MCP_TOKEN=your_read_only_github_token
```

`GROQ_API_KEY` is required. `GROQ_MODEL` may be omitted to use the default. `ALPHAVANTAGE_API_KEY` is needed only for stock-price requests. `GITHUB_MCP_TOKEN` is optional and enables the read-only GitHub MCP server. Keep `.env` private: do not commit or share it.

The app connects to [DeepWiki's public MCP server](https://docs.devin.ai/work-with-devin/deepwiki-mcp) by default and enables [GitHub's read-only MCP server](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md) when `GITHUB_MCP_TOKEN` is set. Use a fine-grained GitHub token with only the repository read permissions you need. Additional remote MCP servers can be added in `remote_mcp_servers.json`; use `remote_mcp_servers.example.json` as a template. Each entry supports HTTPS `streamable_http` or `sse` endpoints. Put authentication values in `.env` and reference their variable names with `headers_env`; do not store tokens in the JSON file. Restart Streamlit after changing the remote server list.

## Run the application

From the repository directory, start Streamlit:

```powershell
uv run streamlit run app.py
```

Open the local URL printed in the terminal, usually `http://localhost:8501`. Stop the server with `Ctrl+C`. After changing Python code, restart Streamlit if the browser does not pick up the update.

To connect to the configured local and remote MCP servers once and print their discovered tool definitions in the terminal, run:

```powershell
uv run python mcp_client.py
```

## Using the chatbot

1. Enter a prompt in the chat box.
2. The assistant responds directly or requests one or more tools.
3. If a tool is requested, LangGraph runs it and returns its result to the model.
4. The model uses the result to create the user-facing answer.

Available tools:

| Tool | Purpose | Configuration |
| --- | --- | --- |
| `search_web_search` | Search for current web information | Internet access |
| `utilities_calculator` | Add, subtract, multiply, or divide two numbers | None |
| `utilities_get_stock_price` | Look up an Alpha Vantage global quote by ticker symbol | `ALPHAVANTAGE_API_KEY` |
| `deepwiki_*` | Ask questions and read documentation for public GitHub repositories | Public remote server |
| `github_*` | Read GitHub repositories and related information using the read-only server | `GITHUB_MCP_TOKEN` |

Use clear requests such as “Search for the current Vice President of India,” “Calculate 42 divided by 6,” or “Get the latest stock price for AAPL.” For stock quotes, provide a ticker symbol when possible.

## How it works

### Application layers

- **`app.py`** is the Streamlit entry point. It imports and runs `main()` from `streamit_frontend_database.py`.
- **`streamit_frontend_database.py`** renders the chat, manages the selected conversation and sidebar, and streams assistant text.
- **`langgraph_database_backend.py`** configures Groq, connects to local MCP servers, builds the asynchronous graph, and persists graph state using the async SQLite checkpointer.
- **`mcp_client.py`** configures the multi-server MCP client, asynchronously loads local and remote tools, and reads additional remote server settings.
- **`mcp_servers.py`** provides both local MCP servers: web search, and calculator/stock tools.
- **`chatbot.db`** is created beside the backend and stores LangGraph checkpoints.

### Tool-calling graph

The graph has a `chat_node` and a `tools` node. At Streamlit startup, `MultiServerMCPClient` loads tools from the local search and utilities servers, DeepWiki, GitHub when configured, and any servers in `remote_mcp_servers.json`; it prints the discovered tool definitions to the terminal and caches them for chat runs. Local servers use stdio; remote servers use HTTPS. Remote tool names are prefixed with their server names to prevent collisions. LangGraph's `tools_condition` routes an assistant tool call to the `ToolNode`; after async MCP tool execution, the graph returns to the chat node so the model can produce a final answer. If no tool call is present, the graph ends that turn. Each async graph operation opens and closes its SQLite checkpointer in the same event loop.

Only configure remote MCP servers you trust. When selected, a remote server receives the tool arguments sent by the model, which may contain parts of the user's request.

The web-search MCP server uses DDGS with Bing, Yahoo, and Brave backends rather than automatic engine selection. This avoids an automatic Wikipedia backend that can fail DNS resolution in some environments. If the configured providers are unreachable, the search tool returns an explicit unavailable result instead of crashing the chat. The utilities server reads `ALPHAVANTAGE_API_KEY` from the project `.env` for stock quotes.

The Streamlit interface consumes LangGraph's async `messages` stream via `st.write_stream`. It displays assistant text from the chat node and skips tool-node output and assistant tool-call chunks. A status container reports direct responses or tool activity and marks the completed response with the tools used. A small display formatter cleans up a known malformed currency multiplication expression without changing other response text.

### Threads and saved conversations

Each conversation has a UUID used as LangGraph's `configurable.thread_id`. The graph's `messages` state uses LangGraph's `add_messages` reducer to append new messages to the selected thread. The SQLite checkpointer stores graph state, including messages needed for future turns and tool calls.

On startup, the sidebar loads saved thread IDs and retrieves each thread's human and assistant messages for display. Tool messages remain in graph state for the model but are omitted from the visible conversation history. Deleting a conversation in the sidebar removes its checkpoint thread from the database.

Conversation state is durable across app restarts because it is stored in `chatbot.db`; Streamlit session state manages the currently displayed conversation list in the browser session. Back up the database if you want to preserve conversations.

## Configuration

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `GROQ_API_KEY` | Yes | None | API key used by `ChatGroq`. |
| `GROQ_MODEL` | No | `openai/gpt-oss-20b` | Groq model identifier. Choose a model available to your Groq account with tool-calling support. |
| `ALPHAVANTAGE_API_KEY` | For stock quotes | None | API key used by the Alpha Vantage stock-price tool. |

The application loads these variables from `.env` in the project root via `python-dotenv`. Environment variables already set in the process are also available.

## Project structure

```text
.
├── app.py                         # Streamlit launch entry point
├── langgraph_database_backend.py  # Groq, MCP client, LangGraph, SQLite
├── mcp_client.py                  # Multi-server MCP client and async tool loading
├── langgraph_tool_backend.py      # Compatibility exports for the tool backend
├── streamit_frontend_database.py  # Chat UI, streaming, conversation sidebar
├── mcp_servers.py                 # Local search and utility MCP servers
├── remote_mcp_servers.example.json # Template for optional remote MCP servers
├── pyproject.toml                 # Project metadata and dependencies
├── uv.lock                        # Resolved dependency versions
├── .env                           # Local API keys and settings; do not commit
└── chatbot.db                     # Local conversation checkpoints
```

## Dependencies

The project dependencies are declared in `pyproject.toml` and pinned in `uv.lock`. They include:

- `streamlit` for the web application
- `langgraph` and `langgraph-checkpoint-sqlite` for graph execution and persistence
- `mcp` and `langchain-mcp-adapters` for the local MCP servers and multi-server client
- `langchain-core` and `langchain-groq` for model integration
- `ddgs` for web-search backends
- `httpx` for asynchronous Alpha Vantage HTTP requests
- `python-dotenv` for loading local environment configuration

After changing dependencies, run `uv sync` to update the environment.

## Troubleshooting

- **Groq authentication error:** check that `GROQ_API_KEY` is set correctly in `.env`, then restart Streamlit.
- **Model unavailable or tool calls are not produced:** verify `GROQ_MODEL` is available to your account and supports tool calling. The model decides whether a tool is appropriate for a prompt; explicitly ask it to use a tool when testing.
- **Stock-price tool reports a missing key:** set `ALPHAVANTAGE_API_KEY` in `.env`. Stock quotes also depend on Alpha Vantage availability and account limits.
- **Web search is unavailable:** confirm internet/DNS access. The search tool uses Bing, Yahoo, and Brave through DDGS; if those providers cannot be reached, the assistant receives an unavailable result and should not claim fresh search findings.
- **MCP tools fail to start:** run `uv sync` from the repository directory and launch Streamlit from the project root so the local stdio server scripts and environment are available.
- **A Python package cannot be imported:** run `uv sync` from the repository directory and relaunch with `uv run streamlit run app.py`.
- **A new UI change is not visible:** stop the running process with `Ctrl+C`, start it again, and test in a new chat. Previously saved messages remain in the database.
- **Conversations are missing:** confirm `chatbot.db` still exists beside `langgraph_database_backend.py`. If it was removed or moved, the saved checkpoints will not be available at that path.

## Privacy and local data

API keys are secrets; do not put real keys in source files or commit `.env`. `chatbot.db` contains saved conversation content and should also be treated as private. Keep local database files out of commits unless you intentionally want to publish their contents.
