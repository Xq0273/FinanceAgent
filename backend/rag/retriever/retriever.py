import asyncio
import logging
import time
from typing import List, Dict, Any, Optional

from llama_index.core import VectorStoreIndex
from llama_index.vector_stores.elasticsearch import ElasticsearchStore, AsyncDenseVectorStrategy, AsyncBM25Strategy
from llama_index.core.vector_stores.types import MetadataFilters, ExactMatchFilter, VectorStoreQueryMode
from llama_index.core.schema import NodeWithScore

from backend.core.settings import settings
from backend.rag.models.embedding_model import get_embedding_model
import threading

logger = logging.getLogger(__name__)


class EnterpriseHybridRetriever:
    _instance: Optional["EnterpriseHybridRetriever"] = None
    _lock: Optional[asyncio.Lock] = None

    def __init__(self):
        self.top_k = None
        self.index_name = None
        self.embed_model = None
        self.dense_vector_store = None
        self.dense_index = None
        self.sparse_vector_store = None
        self.sparse_index = None

    @classmethod
    async def get_instance(cls) -> "EnterpriseHybridRetriever":
        if cls._lock is None:
            cls._lock = asyncio.Lock()

        if cls._instance is None:
            async with cls._lock:
                if cls._instance is None:
                    instance = cls()

                    instance.top_k = settings.retrieval_top_k
                    instance.index_name = settings.es_index_name
                    logger.info(f"正在后台线程异步加载企业级混合检索器 (Top-K: {instance.top_k})...")

                    instance.embed_model = await asyncio.to_thread(
                        get_embedding_model,
                        provider=settings.embed_provider,
                        target_model=settings.embed_model_name,
                    )

                    es_kwargs = {}
                    if settings.es_user and settings.es_password:
                        es_kwargs["basic_auth"] = (settings.es_user, settings.es_password)

                    # 初始化 Dense (稠密) 检索组件
                    instance.dense_vector_store = ElasticsearchStore(
                        index_name=instance.index_name,
                        es_url=settings.es_url,
                        retrieval_strategy=AsyncDenseVectorStrategy(),
                        **es_kwargs
                    )
                    instance.dense_index = VectorStoreIndex.from_vector_store(
                        vector_store=instance.dense_vector_store,
                        embed_model=instance.embed_model
                    )

                    # 初始化 Sparse (稀疏/BM25) 检索组件
                    instance.sparse_vector_store = ElasticsearchStore(
                        index_name=instance.index_name,
                        es_url=settings.es_url,
                        retrieval_strategy=AsyncBM25Strategy(),
                        **es_kwargs
                    )
                    instance.sparse_index = VectorStoreIndex.from_vector_store(
                        vector_store=instance.sparse_vector_store,
                        embed_model=instance.embed_model
                    )

                    logger.info("检索器与本地模型异步初始化完成，已连接至 Elasticsearch。")

                    cls._instance = instance

        return cls._instance

    def _build_metadata_filters(self, filter_dict: Optional[Dict[str, Any]]):
        if not filter_dict:
            return None

        filters = []
        for key, value in filter_dict.items():
            clean_value = value.strip() if isinstance(value, str) else value
            filters.append(ExactMatchFilter(key=key, value=clean_value))

        return MetadataFilters(filters=filters)

    def _rrf_fusion(
            self,
            dense_results: List[NodeWithScore],
            sparse_results: list[NodeWithScore],
            top_k: int,
            k: int = 60
    ) -> List[NodeWithScore]:
        fused_scores = {}
        node_map = {}

        # 给向量检索的命中结果打分
        for rank, node_with_score in enumerate(dense_results):
            node_id = node_with_score.node.node_id
            node_map[node_id] = node_with_score.node
            fused_scores[node_id] = fused_scores.get(node_id, 0.0) + 1.0 / (k + rank + 1)

        # 给全文检索的命中结果打分
        for rank, node_with_score in enumerate(sparse_results):
            node_id = node_with_score.node.node_id
            node_map[node_id] = node_with_score.node
            fused_scores[node_id] = fused_scores.get(node_id, 0.0) + 1.0 / (k + rank + 1)

        reranked_nodes = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)

        final_results = []
        for node_id, rrf_score in reranked_nodes[:top_k]:
            final_results.append(
                NodeWithScore(node=node_map[node_id], score=rrf_score)
            )

        return final_results

    async def retrieve(self, query: str, filter_dict: Optional[Dict[str, Any]] = None) -> List[NodeWithScore]:
        start_time = time.time()
        logger.info(
            f"开始检索 | 查询: {query[:50]}..."
        )
        if settings.keyword_filter_enabled:
            metadata_filters = self._build_metadata_filters(filter_dict)
            if metadata_filters:
                logger.info(
                    f"应用过滤条件: {filter_dict}"
                )
        else:
            metadata_filters = None

        dense_retriever = self.dense_index.as_retriever(
            similarity_top_k=self.top_k,
            vector_store_query_mode=VectorStoreQueryMode.DEFAULT,
            filters=metadata_filters
        )

        sparse_retriever = self.sparse_index.as_retriever(
            similarity_top_k=self.top_k,
            vector_store_query_mode=VectorStoreQueryMode.TEXT_SEARCH,
            filters=metadata_filters
        )

        dense_nodes, sparse_nodes = await asyncio.gather(
            dense_retriever.aretrieve(query),
            sparse_retriever.aretrieve(query)
        )

        logger.info(f"两路召回完毕 | 向量命中: {len(dense_nodes)} | 关键词命中: {len(sparse_nodes)}")

        fused_nodes = self._rrf_fusion(
            dense_results=dense_nodes,
            sparse_results=sparse_nodes,
            top_k=self.top_k
        )

        duration_ms = round((time.time() - start_time) * 1000, 2)
        logger.info(f"RRF融合完成 | 最终输出粗排结果数: {len(fused_nodes)} | 耗时: {duration_ms}ms")

        return fused_nodes


async def get_retriever() -> EnterpriseHybridRetriever:
    return await EnterpriseHybridRetriever.get_instance()
