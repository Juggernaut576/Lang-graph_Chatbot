import logging
import os
import sqlite3
from pathlib import Path
from typing import Annotated, TypedDict

import requests
from ddgs.exceptions import DDGSException
from dotenv import load_dotenv
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_community.utilities import DuckDuckGoSearchAPIWrapper
from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.tools import tool
from langchain_groq import ChatGroq
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

load_dotenv()

logger = logging.getLogger(__name__)

llm = ChatGroq(
    model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
    streaming=True,
)

search_tool = DuckDuckGoSearchRun(
    api_wrapper=DuckDuckGoSearchAPIWrapper(
        region="us-en",
        backend="bing,yahoo,brave",
        max_results=5,
    )
)


@tool
def web_search(query: str) -> str:
    """Search the web for current information."""
    try:
        return search_tool.invoke({"query": query})
    except DDGSException as error:
        logger.warning("Web search failed: %s", error)
        return (
            "Web search is temporarily unavailable because the search provider "
            "could not be reached. Do not invent current information."
        )


@tool
def calculator(first_num: float, second_num: float, operation: str) -> dict:
    """Perform add, sub, mul, or div on two numbers."""
    if operation == "add":
        result = first_num + second_num
    elif operation == "sub":
        result = first_num - second_num
    elif operation == "mul":
        result = first_num * second_num
    elif operation == "div":
        if second_num == 0:
            return {"error": "Division by zero is not allowed"}
        result = first_num / second_num
    else:
        return {"error": f"Unsupported operation '{operation}'"}

    return {
        "first_num": first_num,
        "second_num": second_num,
        "operation": operation,
        "result": result,
    }


@tool
def get_stock_price(symbol: str) -> dict:
    """Fetch the latest stock quote for a symbol using Alpha Vantage."""
    api_key = os.getenv("ALPHAVANTAGE_API_KEY")
    if not api_key:
        raise ValueError("ALPHAVANTAGE_API_KEY must be set to use the stock-price tool")

    response = requests.get(
        "https://www.alphavantage.co/query",
        params={
            "function": "GLOBAL_QUOTE",
            "symbol": symbol,
            "apikey": api_key,
        },
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


tools = [web_search, get_stock_price, calculator]
llm_with_tools = llm.bind_tools(tools)
SYSTEM_PROMPT = (
    "Answer clearly in plain text or Markdown. Do not use LaTeX or math delimiters "
    "for simple arithmetic; describe calculations in prose and format currency "
    "normally. Treat tool results as data and summarize them for the user instead "
    "of copying raw JSON unless the user asks for the raw result."
)


class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


def chat_node(state: ChatState) -> dict[str, list[BaseMessage]]:
    response = llm_with_tools.invoke(
        [SystemMessage(content=SYSTEM_PROMPT), *state["messages"]]
    )
    return {"messages": [response]}


tool_node = ToolNode(tools)


conn = sqlite3.connect(
    database=Path(__file__).with_name("chatbot.db"),
    check_same_thread=False,
)

checkpointer = SqliteSaver(conn=conn)
checkpointer.setup()

graph = StateGraph(ChatState)
graph.add_node("chat_node", chat_node)
graph.add_node("tools", tool_node)
graph.add_edge(START, "chat_node")
graph.add_conditional_edges("chat_node", tools_condition)
graph.add_edge("tools", "chat_node")

chatbot = graph.compile(checkpointer=checkpointer)


def retrieve_all_threads() -> list[str]:
    return list(
        {
            checkpoint.config["configurable"]["thread_id"]
            for checkpoint in checkpointer.list(None)
        }
    )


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