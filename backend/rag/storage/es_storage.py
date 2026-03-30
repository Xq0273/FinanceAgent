import logging
import time
import hashlib
from dataclasses import dataclass
from typing import List

from elasticsearch import Elasticsearch
from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.core.schema import TextNode
from llama_index.vector_stores.elasticsearch import ElasticsearchStore
from llama_index.core.embeddings import BaseEmbedding
from backend.core.settings import settings

logger = logging.getLogger(__name__)


@dataclass
class IngestResult:
    index_name: str
    inserted_count: int
    duration_seconds: float
    status: str


class EnterpriseESIngestor:
    def __init__(
            self,
            embed_model: BaseEmbedding,
    ):
        self.index_name = settings.es_index_name.lower()
        self.vector_dims = settings.vector_dims
        self.es_url = settings.es_url
        self.es_user = settings.es_user
        self.es_password = settings.es_password

        logger.info("初始化向量模型...")

        self.embed_model = embed_model

        es_kwargs = {}
        if self.es_user and self.es_password:
            es_kwargs["basic_auth"] = (self.es_user, self.es_password)
        self.es_client = Elasticsearch(self.es_url, **es_kwargs)

        self._ensure_es_index()

        self.vector_store = ElasticsearchStore(
            index_name=self.index_name,
            es_url=self.es_url,
            **es_kwargs
        )
        self.storage_context = StorageContext.from_defaults(vector_store=self.vector_store)

    def _ensure_es_index(self):
        if self.es_client.indices.exists(index=self.index_name):
            logger.info(
                f"ES索引已存在 | 索引名: {self.index_name}"
            )
            return

        mapping = {
            "mappings": {
                "properties": {
                    "content": {"type": "text"},
                    "embedding": {
                        "type": "dense_vector",
                        "dims": self.vector_dims,
                        "index": True,
                        "similarity": "cosine"
                    },
                    "metadata": {
                        "properties": {
                            "file_name": {"type": "keyword"},
                            "type": {"type": "keyword"},
                            "hierarchy": {"type": "keyword"},
                            "company": {"type": "keyword"},
                            "year": {"type": "keyword"}
                        }
                    }
                }
            }
        }
        self.es_client.indices.create(index=self.index_name, body=mapping)
        logger.info(
            f"ES索引已创建 | 索引名: {self.index_name} | 向量维度: {self.vector_dims}"
        )

    def _generate_deterministic_id(self, node: TextNode) -> str:
        # 文件名 + 页码 + 树形层级 + 文本前100字符
        meta = node.metadata
        file_name = meta.get("file_name", "unknown_file")
        page = meta.get("page_numbers", "0")
        hierarchy = meta.get("hierarchy", "root")

        # 提取更长的前缀以防极端情况下的哈希碰撞
        unique_string = f"{file_name}_{page}_{hierarchy}_{node.text[:100]}"
        return hashlib.md5(unique_string.encode('utf-8')).hexdigest()

    def ingest_nodes(self, nodes: List[TextNode]) -> IngestResult:
        if not nodes:
            return IngestResult(self.index_name, 0, 0.0, "SKIPPED: No nodes provided")
        
        start_time = time.time()
        logger.info(
            f"开始导入ES | 节点数: {len(nodes)}"
        )

        for node in nodes:
            node.id_ = self._generate_deterministic_id(node)

        VectorStoreIndex(
            nodes=nodes,
            storage_context=self.storage_context,
            embed_model=self.embed_model,
            show_progress=True
        )

        duration = time.time() - start_time
        logger.info(
            f"ES导入完成 | 索引: {self.index_name} | 数量: {len(nodes)} | 耗时: {round(duration, 2)}s"
        )

        return IngestResult(
            index_name=self.index_name,  # 索引名
            inserted_count=len(nodes),  # 节点数量
            duration_seconds=duration,  # 持续时间
            status="SUCCESS"  # 状态
        )
