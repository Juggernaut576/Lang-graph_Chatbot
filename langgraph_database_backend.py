import os
import sqlite3
from pathlib import Path
from typing import TypedDict, Annotated

from dotenv import load_dotenv
from langchain_core.messages import BaseMessage
from langchain_groq import ChatGroq
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

load_dotenv()

llm = ChatGroq(model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"), streaming=True)


class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def chat_node(state: ChatState):
    messages = state["messages"]
    response = llm.invoke(messages)
    return {"messages": [response]}


conn = sqlite3.connect(
    database=Path(__file__).with_name("chatbot.db"),
    check_same_thread=False,
)

checkpointer = SqliteSaver(conn=conn)
checkpointer.setup()

graph = StateGraph(ChatState)
graph.add_node("chat_node", chat_node)
graph.add_edge(START, "chat_node")
graph.add_edge("chat_node", END)

chatbot = graph.compile(checkpointer=checkpointer)


def retrieve_all_threads():
    all_threads = set()
    for checkpoint in checkpointer.list(None):
        all_threads.add(checkpoint.config['configurable']['thread_id'])

    return list(all_threads)


def retrieve_thread_history(thread_id: str) -> list[dict[str, str]]:
    state = chatbot.get_state({"configurable": {"thread_id": thread_id}})
    history = []

    for message in state.values.get("messages", []):
        if message.type not in ("human", "ai"):
            continue

        content = message.content
        if isinstance(content, list):
            content = "".join(
                block["text"]
                for block in content
                if isinstance(block, dict) and isinstance(block.get("text"), str)
            )
        elif not isinstance(content, str):
            content = str(content)

        history.append({
            "role": "user" if message.type == "human" else "assistant",
            "content": content,
        })

    return history


def delete_thread(thread_id: str) -> None:
    checkpointer.delete_thread(thread_id)