import argparse
from langchain_core.messages import HumanMessage
from agent.graph import graph


def main() -> None:
    """Run the research agent from the command line."""
    parser = argparse.ArgumentParser(description="Run the LangGraph research agent")
    parser.add_argument("question", help="Research question")
    parser.add_argument(
        "--initial-queries",
        type=int,
        default=3,
        help="Number of initial search queries",
    )
    parser.add_argument(
        "--max-loops",
        type=int,
        default=2,
        help="Maximum number of research loops",
    )
    parser.add_argument(
        "--reasoning-model",
        # default="gemini-2.5-pro-preview-05-06",
        help="Model for the final answer",
    )
    args = parser.parse_args()

    state = {
        "messages": [HumanMessage(content=args.question)],
        "initial_search_query_count": args.initial_queries,
        "max_research_loops": args.max_loops,
        "reasoning_model": args.reasoning_model,
    }

    steps_output = []
    result = None
    for step in graph.stream(state):
        steps_output.append(step)
        print(step)
    
    if steps_output:
        result = steps_output[-1]
    
    messages = result.get("messages", []) if result else []
    if messages:
        final_content = messages[-1].content
        print("\n" + "=" * 50)
        print("最终结果:")
        print(final_content)
        
        # 输出到 md 文件
        with open("research_output.md", "w", encoding="utf-8") as f:
            f.write("# Research Steps Output\n\n")
            for i, step in enumerate(steps_output, 1):
                f.write(f"## Step {i}\n\n")
                f.write(f"```json\n{step}\n```\n\n")
            f.write(f"# 最终结果\n\n{final_content}\n")
        print(f"\n已输出到 research_output.md")


if __name__ == "__main__":
    main()