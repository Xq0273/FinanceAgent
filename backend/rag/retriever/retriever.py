import asyncio
import time
from typing import List, Dict, Any, Optional

from llama_index.core.schema import NodeWithScore, TextNode

from pymilvus import MilvusClient

from backend.core.logger import get_logger
from backend.core.settings import settings
from backend.rag.models.embedding_model import get_embedding_model
from backend.rag.retriever.bm25_manager import BM25Manager

logger = get_logger(__name__)


class EnterpriseHybridRetriever:
    _instance: Optional["EnterpriseHybridRetriever"] = None
    _lock: Optional[asyncio.Lock] = None

    def __init__(self):
        self.top_k = None
        self.embed_model = None
        self.client = None
        self.collection_name = None

    @classmethod
    async def get_instance(cls) -> "EnterpriseHybridRetriever":
        if cls._lock is None:
            cls._lock = asyncio.Lock()

        if cls._instance is None:
            async with cls._lock:
                if cls._instance is None:
                    instance = cls()
                    instance.top_k = settings.retrieval_top_k
                    instance.collection_name = settings.milvus_collection_name
                    logger.info(f"正在后台线程异步加载企业级混合检索器 (Top-K: {instance.top_k})...")

                    instance.embed_model = await asyncio.to_thread(
                        get_embedding_model,
                        provider=settings.embed_provider,
                        target_model=settings.embed_model_name,
                    )

                    def _init_milvus():
                        client = MilvusClient(
                            uri=f"http://{settings.milvus_host}:{settings.milvus_port}",
                            timeout=5
                        )
                        client.load_collection(instance.collection_name)
                        return client

                    try:
                        instance.client = await asyncio.wait_for(
                            asyncio.to_thread(_init_milvus), timeout=10
                        )
                        logger.info("检索器与 Milvus 异步初始化完成")
                    except Exception as e:
                        logger.error(f"Milvus 初始化失败: {type(e).__name__}: {e}")
                        instance.client = None

                    cls._instance = instance

        return cls._instance

    def _build_expr(self, filter_dict: Optional[Dict[str, Any]]) -> Optional[str]:
        if not filter_dict:
            return None
        conditions = []
        for key, value in filter_dict.items():
            clean_value = value.strip() if isinstance(value, str) else value
            if isinstance(clean_value, str):
                clean_value = clean_value.replace('"', '\\"')
            conditions.append(f'{key} == "{clean_value}"')
        return " and ".join(conditions)

    def _to_nodes(self, hits: list) -> list[NodeWithScore]:
        nodes = []
        for hit in hits:
            entity = hit.get("entity", {})
            node = TextNode(
                text=entity.get("text", ""),
                metadata={
                    "file_name": entity.get("file_name", ""),
                    "company": entity.get("company", ""),
                    "year": entity.get("year", ""),
                    "page_numbers": entity.get("page_numbers", ""),
                    "hierarchy": entity.get("hierarchy", ""),
                    "caption": entity.get("caption", ""),
                },
            )
            nodes.append(NodeWithScore(node=node, score=hit.get("distance", 0.0)))
        return nodes

    def _rrf_fusion(
        self,
        dense_nodes: List[NodeWithScore],
        sparse_nodes: list[NodeWithScore],
        top_k: int,
        k: int = 60,
    ) -> List[NodeWithScore]:
        fused_scores = {}
        node_map = {}

        for rank, node_with_score in enumerate(dense_nodes):
            node_id = node_with_score.node.node_id
            node_map[node_id] = node_with_score.node
            fused_scores[node_id] = fused_scores.get(node_id, 0.0) + 1.0 / (k + rank + 1)

        for rank, node_with_score in enumerate(sparse_nodes):
            node_id = node_with_score.node.node_id
            node_map[node_id] = node_with_score.node
            fused_scores[node_id] = fused_scores.get(node_id, 0.0) + 1.0 / (k + rank + 1)

        reranked_nodes = sorted(fused_scores.items(), key=lambda x: x[1], reverse=True)

        final_results = []
        for node_id, rrf_score in reranked_nodes[:top_k]:
            final_results.append(NodeWithScore(node=node_map[node_id], score=rrf_score))

        return final_results

    async def retrieve(self, query: str, filter_dict: Optional[Dict[str, Any]] = None) -> List[NodeWithScore]:
        start_time = time.time()
        logger.info(f"开始检索 | 查询: {query[:50]}...")

        if self.client is None:
            logger.warning("Milvus 客户端未就绪，跳过检索")
            return []

        expr = self._build_expr(filter_dict) if settings.keyword_filter_enabled and filter_dict else None
        if expr:
            logger.info(f"应用过滤条件: {filter_dict}")

        query_embedding = await self.embed_model.aget_query_embedding(query)
        if isinstance(query_embedding, list) and query_embedding:
            logger.info(f"query_embedding type=list len={len(query_embedding)} first_3={query_embedding[:3]}")
        else:
            logger.warning(f"query_embedding unexpected or empty: type={type(query_embedding).__name__} val={query_embedding}")
            return []

        def _search_dense():
            search_params = {"metric_type": "COSINE", "params": {"nprobe": 10}}
            kwargs = dict(
                collection_name=self.collection_name,
                data=[query_embedding],
                anns_field="vector",
                search_params=search_params,
                limit=self.top_k,
                output_fields=["text", "file_name", "company", "year", "page_numbers", "hierarchy", "caption"],
            )
            if expr is not None:
                kwargs["expr"] = expr
            try:
                results = self.client.search(**kwargs)
                return results[0] if results else []
            except Exception as e:
                logger.error(f"稠密搜索失败: {type(e).__name__}: {e}")
                return []

        def _search_sparse():
            bm25_mgr = BM25Manager.get_instance()
            sparse_q = bm25_mgr.encode_query(query)
            if sparse_q is None or not sparse_q:
                logger.info("BM25 未就绪，跳过稀疏搜索")
                return []
            search_params = {"metric_type": "IP"}
            kwargs = dict(
                collection_name=self.collection_name,
                data=[sparse_q],
                anns_field="sparse_vector",
                search_params=search_params,
                limit=self.top_k,
                output_fields=["text", "file_name", "company", "year", "page_numbers", "hierarchy", "caption"],
            )
            if expr is not None:
                kwargs["expr"] = expr
            try:
                results = self.client.search(**kwargs)
                return results[0] if results else []
            except Exception as e:
                logger.error(f"稀疏搜索失败: {type(e).__name__}: {e}")
                return []

        def _search_both():
            dense = _search_dense()
            sparse = _search_sparse()
            return dense, sparse

        dense_hits, sparse_hits = await asyncio.to_thread(_search_both)

        logger.info(f"两路召回完毕 | 向量命中: {len(dense_hits)} | 关键词命中: {len(sparse_hits)}")

        dense_nodes = self._to_nodes(dense_hits)
        sparse_nodes = self._to_nodes(sparse_hits)

        fused_nodes = await asyncio.to_thread(self._rrf_fusion, dense_nodes, sparse_nodes, top_k=self.top_k)

        duration_ms = round((time.time() - start_time) * 1000, 2)
        logger.info(f"RRF融合完成 | 最终输出粗排结果数: {len(fused_nodes)} | 耗时: {duration_ms}ms")

        return fused_nodes


async def get_retriever() -> EnterpriseHybridRetriever:
    return await EnterpriseHybridRetriever.get_instance()
