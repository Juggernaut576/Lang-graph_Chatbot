from collections.abc import Iterator
from uuid import uuid4

import streamlit as st
from langchain_core.messages import HumanMessage

from langgraph_database_backend import (
    chatbot,
    retrieve_all_threads,
    retrieve_thread_history,
)


def generate_thread_id():
    return str(uuid4())


def main():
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
        if thread_id == st.session_state["thread_id"]:
            title = f"Current: {title}"

        if st.sidebar.button(title, key=f"conversation-{thread_id}", use_container_width=True):
            st.session_state["thread_id"] = thread_id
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
            config={"configurable": {"thread_id": st.session_state["thread_id"]}},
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
