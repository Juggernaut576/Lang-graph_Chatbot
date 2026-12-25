import asyncio
import re
from collections.abc import AsyncIterator, Iterator
from uuid import uuid4

import streamlit as st
from langchain_core.messages import HumanMessage

from langgraph_database_backend import (
    delete_thread,
    retrieve_conversations,
    stream_chat,
)
from mcp_client import load_mcp_tools, print_mcp_status


def generate_thread_id():
    return str(uuid4())


@st.cache_resource
def initialize_mcp_servers():
    tools = asyncio.run(load_mcp_tools())
    print_mcp_status(tools)
    return tools


MALFORMED_CURRENCY_MULTIPLICATION = re.compile(
    r"\\?\[\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*\\times\s*"
    r"(\$\s*[0-9][0-9,]*(?:\.[0-9]+)?)\s*;\s*=\s*;\s*"
    r"(\$\s*[0-9][0-9,]*(?:\.[0-9]+)?)\s*\\?\]"
)


def format_assistant_response(content: str) -> str:
    return MALFORMED_CURRENCY_MULTIPLICATION.sub(r"\1 × \2 = \3", content)


async def format_assistant_chunks(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    pending = ""
    async for chunk in chunks:
        pending += chunk
        while pending:
            start = pending.find("[")
            if start == -1:
                yield pending
                pending = ""
                break

            if start > 0 and pending[start - 1] == "\\":
                start -= 1
            if start:
                yield pending[:start]
                pending = pending[start:]

            end = pending.find("]")
            if end == -1:
                break

            yield format_assistant_response(pending[: end + 1])
            pending = pending[end + 1 :]

    if pending:
        yield format_assistant_response(pending)


def follow_chat_output() -> None:
    st.iframe(
        """
        <script>
        const parentWindow = window.parent;
        const doc = parentWindow.document;
        const message = window.frameElement?.closest('[data-testid="stChatMessage"]');

        function findScrollContainer(element) {
            while (element && element !== doc.body) {
                const overflowY = parentWindow.getComputedStyle(element).overflowY;
                if (overflowY === "auto" || overflowY === "scroll") {
                    return element;
                }
                element = element.parentElement;
            }
            return doc.scrollingElement || doc.documentElement;
        }

        const scrollContainer = findScrollContainer(message);
        let shouldFollow = true;

        function updateFollowState() {
            shouldFollow =
                scrollContainer.scrollHeight - scrollContainer.scrollTop -
                scrollContainer.clientHeight < 120;
        }

        function scrollToLatest() {
            if (shouldFollow) {
                scrollContainer.scrollTop = scrollContainer.scrollHeight;
            }
        }

        scrollContainer.addEventListener("scroll", updateFollowState, {passive: true});
        const observer = new MutationObserver(scrollToLatest);
        observer.observe(message || scrollContainer, {
            childList: true,
            characterData: true,
            subtree: true
        });
        scrollToLatest();
        setTimeout(() => {
            observer.disconnect();
            scrollContainer.removeEventListener("scroll", updateFollowState);
        }, 300000);
        </script>
        """,
        width=1,
        height=1,
        alt="Chat auto-scroll observer",
    )


TOOL_STATUS_LABELS = {
    "web_search": "web search",
    "get_stock_price": "stock-price lookup",
    "calculator": "calculator",
}


def tool_status_label(tool_name: str) -> str:
    if tool_name in TOOL_STATUS_LABELS:
        return TOOL_STATUS_LABELS[tool_name]
    for name, label in TOOL_STATUS_LABELS.items():
        if tool_name.endswith(f"_{name}"):
            return label
    return tool_name


def main():
    st.set_page_config(
        page_title="LangGraph Chatbot",
        page_icon="💬",
        layout="wide",
    )
    initialize_mcp_servers()

    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #111827 0%, #1f2937 100%);
        }
        [data-testid="stSidebar"] h1,
        [data-testid="stSidebar"] h2,
        [data-testid="stSidebar"] h3 {
            color: #f9fafb;
        }
        [data-testid="stSidebar"] button {
            border-radius: 8px;
        }
        [data-testid="stSidebar"] [data-testid="stButton"] button {
            min-height: 44px;
            border: none;
            background: transparent;
            color: #f9fafb;
            box-shadow: none;
        }
        [data-testid="stSidebar"] [data-testid="stButton"] button:hover {
            background: transparent;
            color: #ffffff;
        }
        [class*="st-key-chat-tile-"] {
            padding: 2px 4px;
            border-radius: 10px;
            transition: background 160ms ease;
        }
        [class*="st-key-chat-tile-"]:hover {
            background: rgba(255, 255, 255, 0.07);
        }
        [class*="st-key-chat-tile-"] [data-testid="stColumn"] {
            padding: 0;
        }
        [class*="st-key-chat-tile-"] [class*="st-key-delete-"] {
            opacity: 0;
            transition: opacity 160ms ease;
        }
        [class*="st-key-chat-tile-"]:hover [class*="st-key-delete-"] {
            opacity: 1;
        }
        [class*="st-key-chat-tile-"] [class*="st-key-delete-"] button {
            min-height: 44px;
            color: #b8c1cc;
        }
        [class*="st-key-chat-tile-"] [class*="st-key-delete-"] button:hover {
            color: #ff6b6b;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if "thread_id" not in st.session_state:
        st.session_state["thread_id"] = generate_thread_id()
    else:
        st.session_state["thread_id"] = str(st.session_state["thread_id"])

    st.sidebar.title("LangGraph Chatbot")

    if "conversations" not in st.session_state:
        st.session_state["conversations"] = asyncio.run(retrieve_conversations())

    st.session_state["conversations"].setdefault(st.session_state["thread_id"], [])

    if st.sidebar.button("New Chat", use_container_width=True):
        thread_id = generate_thread_id()
        st.session_state["conversations"][thread_id] = []
        st.session_state["thread_id"] = thread_id
        st.rerun()

    st.sidebar.header("My Conversations")

    for thread_id, history in reversed(list(st.session_state["conversations"].items())):
        first_user_message = next(
            (message["content"] for message in history if message["role"] == "user"),
            "New conversation",
        )
        title = first_user_message.replace("\n", " ").strip()
        if len(title) > 35:
            title = f"{title[:32]}..."

        with st.sidebar.container(key=f"chat-tile-{thread_id}", border=False):
            conversation_col, delete_col = st.columns([5, 1], gap="small", vertical_alignment="center")

            is_current = thread_id == st.session_state["thread_id"]
            if conversation_col.button(
                title,
                key=f"conversation-{thread_id}",
                use_container_width=True,
                type="primary" if is_current else "tertiary",
            ):
                st.session_state["thread_id"] = thread_id
                st.rerun()

            if delete_col.button(
                "🗑",
                key=f"delete-{thread_id}",
                help="Delete this chat",
                use_container_width=True,
            ):
                asyncio.run(delete_thread(thread_id))
                del st.session_state["conversations"][thread_id]

                if thread_id == st.session_state["thread_id"]:
                    if st.session_state["conversations"]:
                        st.session_state["thread_id"] = next(
                            reversed(st.session_state["conversations"])
                        )
                    else:
                        st.session_state["thread_id"] = generate_thread_id()
                        st.session_state["conversations"][st.session_state["thread_id"]] = []

                st.rerun()

    message_history = st.session_state["conversations"][st.session_state["thread_id"]]

    if not message_history:
        with st.chat_message("assistant"):
            st.text("Hello! How can I assist you today?")

    for message in message_history:
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                st.markdown(format_assistant_response(message["content"]))
            else:
                st.text(message["content"])

    user_input = st.chat_input("Type your message here...")

    async def stream_response(status) -> AsyncIterator[str]:
        used_tools = []
        final_response_started = False

        async def assistant_chunks() -> AsyncIterator[str]:
            nonlocal final_response_started

            async for message_chunk, metadata in stream_chat(
                [HumanMessage(content=str(user_input))],
                config={
                    "configurable": {"thread_id": st.session_state["thread_id"]},
                    "run_name": "chat_run",
                },
            ):
                node = metadata.get("langgraph_node")
                if node == "chat_node":
                    tool_calls = getattr(message_chunk, "tool_call_chunks", ()) or getattr(
                        message_chunk, "tool_calls", ()
                    )
                    for tool_call in tool_calls:
                        tool_name = tool_call.get("name")
                        if tool_name and tool_name not in used_tools:
                            used_tools.append(tool_name)
                            label = tool_status_label(tool_name)
                            status.update(label=f"Calling {label}...")
                            status.write(f"Calling {label}.")

                elif node == "tools" and getattr(message_chunk, "type", None) == "tool":
                    tool_name = getattr(message_chunk, "name", None)
                    if tool_name:
                        label = tool_status_label(tool_name)
                        status.write(f"{label.capitalize()} complete.")
                    status.update(label="Preparing the answer...")

                if (
                    node != "chat_node"
                    or message_chunk.type not in ("ai", "AIMessageChunk")
                    or getattr(message_chunk, "tool_calls", ())
                    or getattr(message_chunk, "tool_call_chunks", ())
                ):
                    continue

                if not final_response_started:
                    final_response_started = True
                    if used_tools:
                        status.update(label="Writing the final answer...")
                    else:
                        status.update(label="Responding directly...")

                content = message_chunk.content
                if isinstance(content, str):
                    yield content
                elif isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and isinstance(block.get("text"), str):
                            yield block["text"]

        async for chunk in format_assistant_chunks(assistant_chunks()):
            yield chunk
        if used_tools:
            labels = ", ".join(
                tool_status_label(name) for name in used_tools
            )
            status.update(
                label=f"Response complete - used {labels}",
                state="complete",
                expanded=True,
            )
        else:
            status.update(
                label="Response complete - normal chat",
                state="complete",
                expanded=True,
            )

    if user_input:
        message_history.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.text(user_input)

        with st.chat_message("assistant"):
            follow_chat_output()
            with st.status("Starting response...", expanded=True) as response_status:
                ai_message = st.write_stream(stream_response(response_status))

        message_history.append({"role": "assistant", "content": ai_message})


if __name__ == "__main__":
    main()