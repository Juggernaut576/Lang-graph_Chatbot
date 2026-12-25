import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, AsyncIterator, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import BaseMessage, SystemMessage
from langchain_groq import ChatGroq
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from mcp_client import load_mcp_tools

load_dotenv()

DATABASE_PATH = Path(__file__).with_name("chatbot.db")

llm = ChatGroq(
    model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
    streaming=True,
)

SYSTEM_PROMPT = (
    "Answer clearly in plain text or Markdown. Do not use LaTeX or math delimiters "
    "for simple arithmetic; describe calculations in prose and format currency "
    "normally. Treat tool results as data and summarize them for the user instead "
    "of copying raw JSON unless the user asks for the raw result."
)


class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def _format_history(messages: list[BaseMessage]) -> list[dict[str, str]]:
    history = []
    for message in messages:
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


@asynccontextmanager
async def _open_checkpointer() -> AsyncIterator[AsyncSqliteSaver]:
    async with AsyncSqliteSaver.from_conn_string(str(DATABASE_PATH)) as checkpointer:
        await checkpointer.setup()
        yield checkpointer


async def _build_chatbot(checkpointer: AsyncSqliteSaver) -> Any:
    tools = await load_mcp_tools()
    llm_with_tools = llm.bind_tools(tools)

    async def chat_node(state: ChatState) -> dict[str, list[BaseMessage]]:
        response = await llm_with_tools.ainvoke(
            [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
        )
        return {"messages": [response]}

    graph = StateGraph(ChatState)
    graph.add_node("chat_node", chat_node)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "chat_node")
    graph.add_conditional_edges("chat_node", tools_condition)
    graph.add_edge("tools", "chat_node")
    return graph.compile(checkpointer=checkpointer)


async def _get_thread_messages(
    checkpointer: AsyncSqliteSaver, thread_id: str
) -> list[BaseMessage]:
    checkpoint = await checkpointer.aget_tuple(
        {"configurable": {"thread_id": thread_id}}
    )
    if checkpoint is None:
        return []
    return checkpoint.checkpoint["channel_values"].get("messages", [])


async def stream_chat(
    messages: list[BaseMessage], config: dict[str, Any]
) -> AsyncIterator[tuple[BaseMessage, dict[str, Any]]]:
    async with _open_checkpointer() as checkpointer:
        chatbot = await _build_chatbot(checkpointer)
        async for chunk in chatbot.astream(
            {"messages": messages},
            config=config,
            stream_mode="messages",
        ):
            yield chunk


async def retrieve_all_threads() -> list[str]:
    async with _open_checkpointer() as checkpointer:
        return list(
            {
                checkpoint.config["configurable"]["thread_id"]
                async for checkpoint in checkpointer.alist(None)
            }
        )


async def retrieve_thread_history(thread_id: str) -> list[dict[str, str]]:
    async with _open_checkpointer() as checkpointer:
        messages = await _get_thread_messages(checkpointer, thread_id)
    return _format_history(messages)


async def retrieve_conversations() -> dict[str, list[dict[str, str]]]:
    async with _open_checkpointer() as checkpointer:
        thread_ids = {
            checkpoint.config["configurable"]["thread_id"]
            async for checkpoint in checkpointer.alist(None)
        }
        conversations = {}
        for thread_id in thread_ids:
            messages = await _get_thread_messages(checkpointer, thread_id)
            conversations[thread_id] = _format_history(messages)

    return conversations


async def delete_thread(thread_id: str) -> None:
    async with _open_checkpointer() as checkpointer:
        await checkpointer.adelete_thread(thread_id)
