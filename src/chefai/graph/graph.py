from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from .state import ChefState
from .nodes import generate_recipe_node, finalize_node, human_review_node

workflow = StateGraph(state_schema=ChefState)

workflow.add_node("generate_recipe", generate_recipe_node)
workflow.add_node("human_review", human_review_node)
workflow.add_node("finalize", finalize_node)
workflow.add_edge(START, "generate_recipe")
workflow.add_edge("generate_recipe", "human_review")
workflow.add_edge("human_review", "finalize")
workflow.add_edge("finalize", END)
