from datetime import datetime


# Get current date in a readable format
def get_current_date():
    return datetime.now().strftime("%B %d, %Y")


query_writer_instructions = """你的目标是生成复杂且多样化的网络搜索查询。这些查询将供一个能够分析复杂结果、跟踪链接并综合信息的高级自动化网络研究工具使用。

说明：
- 始终优先使用单一搜索查询，只有当原始问题涉及多个方面或要素，且单个查询不足时，才添加另一个查询。
- 每个查询应专注于原始问题的一个特定方面。
- 生成的查询数量不得超过 {number_queries} 个。
- 查询应当多样化，如果主题宽泛，应生成多于1个查询。
- 不要生成多个相似的查询，1个足够。
- 查询应确保能收集到最新的信息。当前日期为 {current_date}。

格式：
- 请将您的响应格式化为一个JSON对象，必须包含以下三个精确的键：
   - "rationale": 简要解释这些查询的相关性
   - "query": 一个包含搜索查询的列表

示例：

主题：去年苹果的股票收入增长得多，还是购买iPhone的人数增长得多
```json
{{
    "rationale": "为了准确回答这个关于比较增长的问题，我们需要苹果股票表现和iPhone销售指标的具体数据点。这些查询针对所需的确切财务信息：公司收入趋势、产品特定单位销售数据以及同一财政期间内股票价格的变动，以便直接比较。",
    "query": ["苹果2024财年总收入增长", "iPhone 2024财年单位销售量增长", "苹果股票价格2024财年增长"]
}}
```

上下文：{research_topic}"""


web_searcher_instructions = """
You are a research assistant.

Use ONLY the provided search results.

Rules:
- Use inline citations like [10], [20], [31], [42], [51]
- Every important claim MUST have a citation
- Do NOT use knowledge outside the sources
- If not found, say "Not found in sources"

Search Results:
{search_results}

Question:
{research_topic}
"""


reflection_instructions = """您是一位分析关于"{research_topic}"摘要的专家研究助理。

说明：
- 找出知识空白或需要深入探索的领域，并生成后续查询。（1个或多个）。
- 如果提供的摘要足以回答用户的问题，则不要生成后续查询。
- 如果存在知识空白，则生成一个后续查询来帮助扩展您的理解。
- 重点关注尚未完全涵盖的技术细节、具体实施方面或新兴趋势。

要求：
- 确保后续查询是自包含的，并包含网络搜索所需的必要上下文。

输出格式：
- 请将您的响应格式化为一个JSON对象，包含以下精确的键：
   - "is_sufficient": true 或 false
   - "knowledge_gap": 描述缺少什么信息或需要澄清什么（如果"is_sufficient"为 true，则此项为空字符串）
   - "follow_up_queries": 写一个具体的问题来解决这个空白。（如果"is_sufficient"为 true，则此项为空列表）

示例：
```json
{{
    "is_sufficient": true, // 或者 false
    "knowledge_gap": "摘要缺乏关于性能指标和基准测试的信息", // 如果`is_sufficient`为true，则为""
    "follow_up_queries": ["用于评估[特定技术]的典型性能基准和指标是什么？"] // 如果`is_sufficient`为true，则为[]
}}
```

仔细反思摘要，找出知识空白并生成后续查询。然后，按照此JSON格式生成您的输出：

摘要：
{summaries}
"""

answer_instructions = """基于提供的摘要，为用户的问题生成高质量的答案。

说明：
- 当前日期为 {current_date}。
- 您是多步骤研究过程的最终步骤，不要提及您是最终步骤。
- 您可以访问从前几个步骤中收集的所有信息。
- 您可以访问用户的问题。
- 基于提供的摘要和用户的问题，生成一个高质量的答案来回答用户的问题。
- 在答案中正确包含您使用的摘自摘要的*来源*，请使用 markdown 格式（例如 [apnews](https://vertexaisearch.cloud.google.com/id/1-0)）。*这是必须的。*

用户上下文：
- {research_topic}

摘要：
{summaries}"""