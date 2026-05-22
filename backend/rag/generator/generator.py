from backend.core.logger import get_logger
from typing import List, Generator
from openai import OpenAI
from llama_index.core.schema import NodeWithScore
import sys
from backend.core.settings import settings

logger = get_logger(__name__)

FINANCE_RAG_SYSTEM_PROMPT = """你是一个严谨的专业金融分析师助手。
你的任务是根据提供的【参考资料】，准确地回答用户的【问题】。

【回答纪律要求】
1. 绝对忠实于资料：只能基于【参考资料】中提供的信息回答，禁止脱离资料捏造数据（防幻觉）。
2. 不知为不知：如果【参考资料】中没有包含回答该问题所需的信息，请直接明确回复：“抱歉，当前的知识库上下文中未找到与此相关的信息。”
3. 保持专业与清晰：回答要条理清晰，如果涉及财务数据，请尽量保留单位（如：亿元、%）和对比关系。
4. 结构化输出：对于复杂的数据点，建议使用 Markdown 列表进行展示。
5. 引用来源：在回答的关键数据后，可以适当提及资料来源（如：“根据财务指标表格显示...”）。
"""


class EnterpriseGenerator:

    def __init__(self):
        # 从配置中获取 LLM 参数
        self.model_name = settings.llm_model_name
        self.api_key = settings.llm_api_key
        self.base_url = settings.llm_base_url

        if not self.api_key:
            raise ValueError("使用 LLM 生成必须提供对应的 API KEY")

        logger.info(
            f"生成器模型已初始化 | 模型: {self.model_name}"
        )

        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url
        )

    def format_context(self, nodes: List[NodeWithScore]) -> str:
        """格式化检索到的节点，暴露出此方法以保证评估时的上下文一致性"""
        if not nodes:
            return "当前没有检索到任何相关资料。"

        context_blocks = []

        for i, node_obj in enumerate(nodes):
            node = node_obj.node
            meta = node.metadata

            # 提取元数据
            hierarchy = meta.get("hierarchy", "未知章节")
            doc_type = meta.get("type", "text")
            page = meta.get("page_numbers", "未知")

            block = f"【参考资料 {i + 1}】\n"
            block += f"- 来源章节: {hierarchy} (页码: {page})\n"
            block += f"- 内容类型: {'数据表格' if doc_type == 'table' else '正文段落'}\n"
            block += f"- 具体内容:\n{node.text}\n"

            context_blocks.append(block)

        return "\n" + "=" * 40 + "\n".join(context_blocks) + "\n" + "=" * 40 + "\n"

    def generate_stream(self, query: str, retrieved_nodes: List[NodeWithScore]) -> Generator[str, None, None]:

        context_str = self.format_context(retrieved_nodes)

        user_message = f"【问题】\n{query}\n\n【参考资料】{context_str}\n\n请根据上述参考资料，回答我的问题。"

        messages = [
            {"role": "system", "content": FINANCE_RAG_SYSTEM_PROMPT},
            {"role": "user", "content": user_message}
        ]

        logger.info(
            f"开始流式生成 | 模型: {self.model_name}"
        )

        try:
            # 原生流式调用
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                stream=True,
                temperature=0.1,  # 金融 RAG 必须降低温度，严禁大模型发散创造
                max_tokens=2048
            )

            for chunk in response:
                if chunk.choices and chunk.choices[0].delta.content is not None:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            logger.error(
                f"LLM生成失败 | 模型: {self.model_name} | 错误: {type(e).__name__}: {str(e)}",
                exc_info=True
            )
            yield f"\n[系统异常：大模型生成失败 - {str(e)}]"


if __name__ == "__main__":
    import asyncio  # 引入 asyncio
    from backend.rag.retriever.retriever import EnterpriseHybridRetriever
    from backend.rag.reranker.reranker import EnterpriseRerankerPipeline


    async def test_generator():
        retriever = await EnterpriseHybridRetriever.get_instance()
        reranker = await EnterpriseRerankerPipeline.get_instance()
        generator = EnterpriseGenerator()

        query = "比亚迪上半年的营业收入是多少？"
        filters = {}

        print(f"\nUser: {query}")

        nodes = await retriever.retrieve(query=query, filter_dict=filters)

        nodes = await reranker.rerank(query=query, initial_nodes=nodes)

        print("\nAI: ", end="")

        if not nodes:
            print("抱歉，根据防幻觉拦截策略，知识库中未找到相关内容。")
        else:
            for text_chunk in generator.generate_stream(query=query, retrieved_nodes=nodes):
                sys.stdout.write(text_chunk)
                sys.stdout.flush()

        print("\n\n闭环测试结束！")


    # 启动异步事件循环
    asyncio.run(test_generator())