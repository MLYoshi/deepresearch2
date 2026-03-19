import argparse
import json
from datetime import datetime
from langchain_core.messages import HumanMessage
from agent.graph import graph


def save_steps_to_md(graph, input_state, file_path="debug.md"):
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(f"# LangGraph Debug Log\n\n")
        f.write(f"**Time:** {datetime.now()}\n\n")
        f.write(f"## Input State\n```json\n{json.dumps(input_state, indent=2, ensure_ascii=False, default=str)}\n```\n\n")

        step_count = 0

        for step in graph.stream(input_state):
            print(step)
            step_count += 1
            for node, value in step.items():
                f.write(f"---\n")
                f.write(f"## Step {step_count}: `{node}`\n\n")

                # 输出内容
                try:
                    content = json.dumps(value, indent=2, ensure_ascii=False, default=str)
                except:
                    content = str(value)

                f.write(f"```json\n{content}\n```\n\n")

    print(f"✅ Debug 已保存到 {file_path}")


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
        default="nvidia/nemotron-3-super-120b-a12b:free",
        help="Model for the final answer",
    )
    args = parser.parse_args()

    state = {
        "messages": [HumanMessage(content=args.question)],
        "initial_search_query_count": args.initial_queries,
        "max_research_loops": args.max_loops,
        "reasoning_model": args.reasoning_model,
    }

    save_steps_to_md(graph, state)


if __name__ == "__main__":
    main()