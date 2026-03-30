import os
import logging
import pandas as pd
import asyncio

import nest_asyncio

nest_asyncio.apply()

from datasets import Dataset
from ragas import evaluate

from ragas.metrics import (
    Faithfulness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall
)

from langchain_openai import ChatOpenAI
from ragas.llms import LangchainLLMWrapper
from ragas.embeddings import HuggingFaceEmbeddings as RagasHFEmbeddings

from backend.core.settings import settings
from backend.rag.retriever.retriever import EnterpriseHybridRetriever
from backend.rag.reranker.reranker import EnterpriseRerankerPipeline
from backend.rag.generator.generator import EnterpriseGenerator

logger = logging.getLogger(__name__)


class RagasEvaluator:
    def __init__(self):
        logger.info(f"启动RAG 评估器")

        llm_model = getattr(settings, "llm_model_name", "qwen-max")
        api_key = getattr(settings, "llm_api_key", os.getenv("DASHSCOPE_API_KEY"))
        base_url = getattr(settings, "llm_base_url", "https://dashscope.aliyuncs.com/compatible-mode/v1")

        base_llm = ChatOpenAI(
            api_key=api_key,
            base_url=base_url,
            model=llm_model,
            max_tokens=4096,
            timeout=120.0,
            max_retries=1
        )
        self.generator_llm = LangchainLLMWrapper(base_llm)

        embed_model = getattr(settings, "embed_model_name", "BAAI/bge-large-zh-v1.5")
        self.generator_embeddings = RagasHFEmbeddings(model=embed_model)

        self.faith = Faithfulness(llm=self.generator_llm)
        self.answer_rel = AnswerRelevancy(llm=self.generator_llm, embeddings=self.generator_embeddings)
        self.context_prec = ContextPrecision(llm=self.generator_llm)
        self.context_rec = ContextRecall(llm=self.generator_llm)

    async def run_evaluation(self, testset_csv_path: str):
        logger.info(f"开始评估 | 测试集: {testset_csv_path}")
        df = pd.read_csv(testset_csv_path)

        retriever = EnterpriseHybridRetriever()
        reranker = EnterpriseRerankerPipeline()
        generator = EnterpriseGenerator()

        questions = []
        answers = []
        contexts_list = []
        ground_truths = []

        for idx, row in df.iterrows():
            question = row.get("user_input")
            reference = row.get("reference")
            logger.info(f"业务链路处理第 {idx + 1}/{len(df)} 题: {question}")

            raw_nodes = await retriever.retrieve(query=question)
            final_nodes = reranker.rerank(query=question, initial_nodes=raw_nodes)

            individual_contexts = [node.node.text for node in final_nodes] if final_nodes else ["无检索结果"]

            answer_text = ""
            if final_nodes:
                for chunk in generator.generate_stream(query=question, retrieved_nodes=final_nodes):
                    answer_text += chunk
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
            "ground_truths": ground_truths
        }
        dataset = Dataset.from_dict(data)

        logger.info(f"数据收集完毕，正在将考卷统一提交给裁判组...")
        result = evaluate(
            dataset=dataset,
            metrics=[
                self.context_prec,
                self.context_rec,
                self.faith,
                self.answer_rel
            ],
            raise_exceptions=False
        )

        print("\n" + "=" * 70)
        print("最终金融 RAG 企业级成绩单")
        print("=" * 70)
        print(result)

        result_df = result.to_pandas()
        result_df.to_csv("evaluation_results_detailed.csv", index=False)
        logger.info(f"评估彻底通关！详细得分明细已保存至: evaluation_results_detailed.csv")


async def main():
    evaluator = RagasEvaluator()
    csv_filename = "byd_golden_dataset.csv"

    if not os.path.exists(csv_filename):
        logger.error(f"找不到测试集文件 {csv_filename}！")
        return

    await evaluator.run_evaluation(csv_filename)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    asyncio.run(main())
