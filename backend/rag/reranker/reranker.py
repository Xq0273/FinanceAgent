import logging
import math
import time
import asyncio
from typing import List, Optional
import threading
from llama_index.core.postprocessor.types import BaseNodePostprocessor
from llama_index.core.schema import NodeWithScore, QueryBundle

from backend.core.settings import settings
from backend.rag.models.rerank_model import get_reranker_model

logger = logging.getLogger(__name__)


class ThresholdCutoffPostprocessor(BaseNodePostprocessor):
    threshold: float

    def __init__(self, threshold: float = 0.3):
        super().__init__(threshold=threshold)

    @classmethod
    def class_name(cls) -> str:
        return "ThresholdCutoffPostprocessor"

    def _postprocess_nodes(
            self, nodes: List[NodeWithScore], query_bundle: Optional[QueryBundle] = None
    ) -> List[NodeWithScore]:

        def sigmoid(x: float) -> float:
            try:
                return 1 / (1 + math.exp(-x))
            except OverflowError:
                return 0.0 if x < 0 else 1.0

        filtered_nodes = []
        for node in nodes:
            raw_score = node.score if node.score is not None else -100.0
            normalized_score = sigmoid(raw_score)

            if normalized_score >= self.threshold:
                node.score = normalized_score
                filtered_nodes.append(node)

        if not filtered_nodes:
            logger.warning(
                f"重排过滤 | 阈值: {self.threshold} | 输入数量: {len(nodes)}"
            )

        return filtered_nodes


class EnterpriseRerankerPipeline:
    _instance: Optional["EnterpriseRerankerPipeline"] = None
    _lock: Optional[asyncio.Lock] = None

    def __init__(self):
        self.threshold = None
        self.base_reranker = None
        self.cutoff_filter = None

    @classmethod
    async def get_instance(cls) -> "EnterpriseRerankerPipeline":

        if cls._lock is None:
            cls._lock = asyncio.Lock()

        if cls._instance is None:
            async with cls._lock:
                if cls._instance is None:
                    instance = cls()
                    instance.threshold = settings.rerank_threshold

                    logger.info("正在后台线程异步加载重排模型...")

                    instance.base_reranker = await asyncio.to_thread(
                        get_reranker_model,
                        target_model=settings.rerank_model_name,
                        provider=settings.rerank_provider,
                        top_n=settings.rerank_top_n,
                    )

                    instance.cutoff_filter = ThresholdCutoffPostprocessor(threshold=instance.threshold)

                    logger.info("重排管道异步初始化完成")
                    cls._instance = instance

        return cls._instance

    async def rerank(self, query: str, initial_nodes: List[NodeWithScore]):
        start_time = time.time()
        if not initial_nodes:
            return []

        logger.info(
            f"开始重排 | 输入数量: {len(initial_nodes)}"
        )

        query_bundle = QueryBundle(query_str=query)
        reranked_nodes = await asyncio.to_thread(
            self.base_reranker.postprocess_nodes,
            nodes=initial_nodes,
            query_bundle=query_bundle
        )

        final_nodes = self.cutoff_filter.postprocess_nodes(
            nodes=reranked_nodes, query_bundle=query_bundle
        )

        duration_ms = round((time.time() - start_time) * 1000, 2)
        logger.info(
            f"重排完成 | 输入数量: {len(initial_nodes)} | 输出数量: {len(final_nodes)} | 耗时: {duration_ms}ms"
        )
        return final_nodes


async def get_reranker() -> EnterpriseRerankerPipeline:
    return await EnterpriseRerankerPipeline.get_instance()