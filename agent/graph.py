import os

from agent.tools_and_schemas import SearchQueryList, Reflection
from dotenv import load_dotenv
from langchain_core.messages import AIMessage
from langgraph.types import Send
from langgraph.graph import StateGraph
from langgraph.graph import START, END
from langchain_core.runnables import RunnableConfig

from agent.state import (
    OverallState,
    QueryGenerationState,
    ReflectionState,
    WebSearchState,
)

from langchain_openai import ChatOpenAI

from agent.configuration import Configuration
from agent.prompts import (
    get_current_date,
    query_writer_instructions,
    web_searcher_instructions,
    reflection_instructions,
    answer_instructions,
)

from agent.utils import (
    get_citations,
    get_research_topic,
    insert_citation_markers,
    resolve_urls,
    format_search_results_for_prompt,  # 新增
    deduplicate_sources,  # 新增
)

from langgraph.types import Send

# 添加搜索工具依赖
from langchain_community.tools import DuckDuckGoSearchResults, TavilySearchResults
# from langchain.tools import DuckDuckGoSearchResults


load_dotenv()

# 搜索工具初始化（Tavily 需要 API key，DuckDuckGo 免费）
search_tool = TavilySearchResults(max_results=5)
# search_tool = DuckDuckGoSearchResults(num_results=5,output_format="list")


def generate_query(
    state: OverallState, 
    config: RunnableConfig
) -> QueryGenerationState:
    """LangGraph 节点，根据用户问题生成搜索查询

    使用 Gemini 2.0 Flash 根据用户问题创建优化的网络研究搜索查询。

    参数：
    state: 包含用户问题的当前图状态
    config: 可运行对象的配置，包括 LLM 提供者设置返回值：
    包含状态更新的字典，其中 search_query 键存储生成的查询。
    """
    configurable = Configuration.from_runnable_config(config)

    # check for custom initial search query count
    if state.get("initial_search_query_count") is None:
        state["initial_search_query_count"] = configurable.number_of_initial_queries

    # 改为openai api
    llm = ChatOpenAI(
        model=configurable.query_generator_model,  # 如 "gpt-4o", "gpt-3.5-turbo" 等
        temperature=0.4,
        max_retries=2,
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    )

    structured_llm = llm.with_structured_output(SearchQueryList)

    # Format the prompt
    current_date = get_current_date()
    formatted_prompt = query_writer_instructions.format(
        current_date=current_date,
        research_topic=get_research_topic(state["messages"]),
        number_queries=state["initial_search_query_count"],
    )
    # Generate the search queries
    result = structured_llm.invoke(formatted_prompt)
    return {"query_list": result.query}


def continue_to_web_research(
    state: QueryGenerationState
):
    """LangGraph 节点，将搜索查询发送到网络研究节点。
    这是用于为每个搜索查询生成 n 个网络研究节点。
    """
    return [
        Send("web_research", {"search_query": search_query, "id": int(idx)})
        for idx, search_query in enumerate(state["query_list"])
    ]


def web_research(
    state: WebSearchState,
    config: RunnableConfig
) -> OverallState:
    """网络研究 - 使用外部搜索 + OpenAI 分析"""
    
    configurable = Configuration.from_runnable_config(config)

    # ✅ 1. 使用外部搜索工具替代 Gemini 的原生搜索
    try:
        raw_results = search_tool.invoke(state["search_query"])
    except Exception as e:
        # 降级处理：如果没有搜索工具，直接询问 LLM
        raw_results = []
        print(f"Search failed: {e}")
    # 格式化搜索结果用于 prompt
    search_context = ""
    sources_mapping = []  # 用于后续引用

    if raw_results:
        formatted_results = []

        # 👉 关键：统一成 list
        if isinstance(raw_results, str):
            raw_results = [raw_results]

        # 使用唯一前缀 + idx，确保每个 web_research 的编号唯一
        unique_prefix = state["id"]
        for idx, result in enumerate(raw_results, 1):
            if isinstance(result, dict):
                title = result.get("title", result.get("name", "Unknown"))
                url = result.get("url", result.get("link", "N/A"))
                content = result.get("content", result.get("snippet", result.get("body", "N/A")))

            elif isinstance(result, str):
                # 👉 兼容字符串结果
                title = f"Result {unique_prefix}-{idx}"
                url = "N/A"
                content = result

            else:
                # 👉 兜底（比如 None / weird object）
                title = f"Result {unique_prefix}-{idx}"
                url = "N/A"
                content = str(result)

            formatted_results.append(f"[{unique_prefix}{idx}] {title}\n{content}\nURL: {url}")
            sources_mapping.append({
                "id": f"{unique_prefix}{idx}",
                "short_url": f"[{unique_prefix}{idx}]",
                "value": url,
                "title": title
            })

        search_context = "\n\n".join(formatted_results)
    
    # ✅ 2. 使用 OpenAI 分析搜索结果
    formatted_prompt = web_searcher_instructions.format(
        current_date=get_current_date(),
        research_topic=state["search_query"],
        search_results=search_context or "No search results available. Please answer based on your knowledge.",
    )
    llm = ChatOpenAI(
        model=configurable.query_generator_model,
        temperature=0,
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    )
    
    response = llm.invoke(formatted_prompt)
    
    # ✅ 3. 构建兼容的返回格式
    # 在回答中插入引用标记（简化版）
    modified_text = response.content
    
    # 如果搜索结果存在，确保引用被标注
    if sources_mapping:
        # 尝试让 LLM 在回答中使用 [1], [2] 等引用格式
        # 或者在后处理中添加来源列表
        modified_text += "\n\n---\n**Sources:**\n" + "\n".join([
            f"{s['short_url']} {s['title']} - {s['value']}"
            for s in sources_mapping
        ])
    
    sources_gathered = [
        {"short_url": s["short_url"], "value": s["value"]}
        for s in sources_mapping
    ]
    return {
        "sources_gathered": sources_gathered,
        "search_query": [state["search_query"]],
        "web_research_result": [modified_text],
    }

def reflection(
    state: OverallState, 
    config: RunnableConfig
) -> ReflectionState:
    """LangGraph 节点，识别知识差距并生成潜在的后续查询。

    分析当前摘要以识别需要进一步研究的领域，并生成潜在的后续查询。使用结构化输出以 JSON 格式提取后续查询。

    参数：
    state: 当前图状态，包含运行中的摘要和研究主题
    config: 可运行对象的配置，包括 LLM 提供者设置

    返回值：
    包含状态更新的字典，其中 search_query 键存储生成的后续查询。
    """
    configurable = Configuration.from_runnable_config(config)
    # Increment the research loop count and get the reasoning model
    state["research_loop_count"] = state.get("research_loop_count", 0) + 1
    reasoning_model = state.get("reasoning_model") or configurable.reflection_model

    # Format the prompt
    current_date = get_current_date()
    formatted_prompt = reflection_instructions.format(
        current_date=current_date,
        research_topic=get_research_topic(state["messages"]),
        summaries="\n\n---\n\n".join(state["web_research_result"]),
    )
    # init Reasoning Model
    # 改为openai api
    llm = ChatOpenAI(
        model=reasoning_model,  # 如 "gpt-4o", "gpt-3.5-turbo" 等
        temperature=0.4,
        max_retries=2,
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    )

    result = llm.with_structured_output(Reflection).invoke(formatted_prompt)

    return {
        "is_sufficient": result.is_sufficient,
        "knowledge_gap": result.knowledge_gap,
        "follow_up_queries": result.follow_up_queries,
        "research_loop_count": state["research_loop_count"],
        "number_of_ran_queries": len(state["search_query"]),
    }

def evaluate_research(
    state: ReflectionState,
    config: RunnableConfig,
) -> OverallState:
    """LangGraph 路由函数，决定研究流程的下一步。

    根据配置的最大研究循环次数，通过决定是继续收集信息还是最终确定摘要来控制研究循环。

    参数：
    state: 当前图状态，包含研究循环计数
    config: 可运行对象的配置，包括 max_research_loops 设置返回值：
    字符串字面量，表示下一个要访问的节点（“web_research”或“finalize_summary”）。
    """
    configurable = Configuration.from_runnable_config(config)
    max_research_loops = (
        state.get("max_research_loops")
        if state.get("max_research_loops") is not None
        else configurable.max_research_loops
    )
    if state["is_sufficient"] or state["research_loop_count"] >= max_research_loops:
        return "finalize_answer"
    else:
        return [
            Send(
                "web_research",
                {
                    "search_query": follow_up_query,
                    "id": state["number_of_ran_queries"] + int(idx),
                },
            )
            for idx, follow_up_query in enumerate(state["follow_up_queries"])
        ]

def finalize_answer(state: OverallState, config: RunnableConfig):
    """LangGraph 结点，用于最终确定研究摘要。

    通过去重和格式化来源，并将它们与进行中的摘要结合，来准备最终输出，从而创建结构良好、引用正确的研究报告。

    参数：
        state: 包含已收集到的进行中摘要和来源的当前图状态

    返回：
        包含状态更新的字典，其中`running_summary`键包含带来源的格式化最终摘要
    """
    configurable = Configuration.from_runnable_config(config)
    reasoning_model = state.get("reasoning_model") or configurable.answer_model

    # Format the prompt
    current_date = get_current_date()
    formatted_prompt = answer_instructions.format(
        current_date=current_date,
        research_topic=get_research_topic(state["messages"]),
        summaries="\n---\n\n".join(state["web_research_result"]),
    )

    # init Reasoning Model
    # 改为openai api
    llm = ChatOpenAI(
        model=reasoning_model,  # 如 "gpt-4o", "gpt-3.5-turbo" 等
        temperature=0.4,
        max_retries=2,
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    )
    result = llm.invoke(formatted_prompt)

    # Replace the short urls with the original urls and add all used urls to the sources_gathered
    # unique_sources = []
    for source in state["sources_gathered"]:
        if source["short_url"] in result.content:
            result.content = result.content.replace(
                source["short_url"], source["value"]
            )
            # unique_sources.append(source)

    return {
        "messages": [AIMessage(content=result.content)],
        "sources_gathered": state["sources_gathered"],
    }


# Create our Agent Graph
builder = StateGraph(OverallState, config_schema=Configuration)

# Define the nodes we will cycle between
builder.add_node("generate_query", generate_query)
builder.add_node("web_research", web_research)
builder.add_node("reflection", reflection)
builder.add_node("finalize_answer", finalize_answer)

# Set the entrypoint as `generate_query`
# This means that this node is the first one called
builder.add_edge(START, "generate_query")
# Add conditional edge to continue with search queries in a parallel branch
builder.add_conditional_edges(
    "generate_query", continue_to_web_research, ["web_research"]
)
# Reflect on the web research
builder.add_edge("web_research", "reflection")
# Evaluate the research
builder.add_conditional_edges(
    "reflection", evaluate_research, ["web_research", "finalize_answer"]
)
# Finalize the answer
builder.add_edge("finalize_answer", END)

graph = builder.compile(name="pro-search-agent")