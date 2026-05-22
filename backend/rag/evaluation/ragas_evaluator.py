from backend.core.logger import get_logger
import os
import logging
import pandas as pd
import asyncio

import nest_asyncio
nest_asyncio.apply()

from datasets import Dataset
from ragas import evaluate
from ragas.metrics import (
    faithfulness,
    answer_relevancy,
    context_precision,
    context_recall,
)
from ragas.llms import LangchainLLMWrapper
from ragas.embeddings import HuggingFaceEmbeddings as RagasHFEmbeddings

from backend.core.factory import get_chat_model
from backend.core.settings import settings
from backend.rag.retriever.retriever import EnterpriseHybridRetriever
from backend.rag.reranker.reranker import EnterpriseRerankerPipeline
from backend.rag.generator.generator import EnterpriseGenerator

logger = get_logger(__name__)


class RagasEvaluator:
    def __init__(self):
        logger.info("启动 RAG 评估器")

        base_llm = get_chat_model(
            settings.llm_model_name,
            settings.llm_base_url,
            settings.llm_api_key,
        )
        self.generator_llm = LangchainLLMWrapper(base_llm)
        self.generator_embeddings = RagasHFEmbeddings(
            model=settings.embed_model_name,
        )

    async def run_evaluation(self, testset_csv_path: str):
        logger.info(f"开始评估 | 测试集: {testset_csv_path}")
        df = pd.read_csv(testset_csv_path)

        retriever = await EnterpriseHybridRetriever.get_instance()
        reranker = await EnterpriseRerankerPipeline.get_instance()
        generator = EnterpriseGenerator()

        questions = []
        answers = []
        contexts_list = []
        ground_truths = []

        for idx, row in df.iterrows():
            question = row.get("user_input")
            reference = row.get("reference")
            logger.info(f"处理第 {idx + 1}/{len(df)} 题: {question}")

            raw_nodes = await retriever.retrieve(query=question)
            final_nodes = await reranker.rerank(query=question, initial_nodes=raw_nodes)

            individual_contexts = [node.node.text for node in final_nodes] if final_nodes else ["无检索结果"]

            answer_text = ""
            if final_nodes:
                chunks = await asyncio.to_thread(
                    lambda: list(generator.generate_stream(query=question, retrieved_nodes=final_nodes))
                )
                answer_text = "".join(chunks)
            else:
                answer_text = "抱歉，知识库中未找到相关内容。"

            questions.append(question)
            answers.append(answer_text)
            contexts_list.append(individual_contexts)
            ground_truths.append([reference])

        data = {
            "question": questions,
            "answer": answers,
            "contexts": contexts_list,
            "ground_truth": [gt[0] for gt in ground_truths],
            "ground_truths": ground_truths,
        }
        dataset = Dataset.from_dict(data)

        logger.info("数据收集完毕，提交裁判组评分...")
        result = evaluate(
            dataset=dataset,
            metrics=[
                context_precision,
                context_recall,
                faithfulness,
                answer_relevancy,
            ],
            llm=self.generator_llm,
            embeddings=self.generator_embeddings,
            raise_exceptions=False,
        )

        print("\n" + "=" * 70)
        print("最终金融 RAG 企业级成绩单")
        print("=" * 70)
        print(result)

        result_df = result.to_pandas()
        result_df.to_csv("evaluation_results_detailed.csv", index=False)
        logger.info("详细得分明细已保存至 evaluation_results_detailed.csv")


async def main():
    evaluator = RagasEvaluator()
    csv_filename = "byd_golden_dataset.csv"

    if not os.path.exists(csv_filename):
        logger.error(f"找不到测试集文件 {csv_filename}！")
        return

    await evaluator.run_evaluation(csv_filename)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    asyncio.run(main())
