from typing import Annotated, TypedDict, Optional
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class ChefState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    preferences: dict
    available_ingredients: list[str]
    proposed_recipe:dict | None
    approved: bool | None
    feedback: str | None
    needs_human_review: bool
    