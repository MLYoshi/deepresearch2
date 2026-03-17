# run.py
from langchain_core.messages import HumanMessage
from agent.graph import graph

input_state = {"messages": [HumanMessage(content="写一段关于AI趋势的调研结论")], "max_research_loops": 1}
# result = graph.invoke(state)
# print(result["messages"][-1].content)
for step in graph.stream(input_state):
    print(step)