from collections.abc import Iterator
from uuid import uuid4

import streamlit as st
from langchain_core.messages import HumanMessage

from langgraph_database_backend import (
    chatbot,
    delete_thread,
    retrieve_all_threads,
    retrieve_thread_history,
)


def generate_thread_id():
    return str(uuid4())


def main():
    st.set_page_config(
        page_title="LangGraph Chatbot",
        page_icon="💬",
        layout="wide",
    )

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
        thread_ids = retrieve_all_threads()
        st.session_state["conversations"] = {
            thread_id: retrieve_thread_history(thread_id)
            for thread_id in thread_ids
        }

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
                delete_thread(thread_id)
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
                st.markdown(message["content"])
            else:
                st.text(message["content"])

    user_input = st.chat_input("Type your message here...")

    def stream_response() -> Iterator[str]:
        for message_chunk, _ in chatbot.stream(
            {"messages": [HumanMessage(content=str(user_input))]},
            config={
                "configurable": {"thread_id": st.session_state["thread_id"]},
                "run_name": "chat_run",
            },
            stream_mode="messages",
        ):
            content = message_chunk.content
            if isinstance(content, str):
                yield content
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and isinstance(block.get("text"), str):
                        yield block["text"]

    if user_input:
        message_history.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.text(user_input)

        with st.chat_message("assistant"):
            ai_message = st.write_stream(stream_response)

        message_history.append({"role": "assistant", "content": ai_message})


if __name__ == "__main__":
    main()