import time
import hashlib
from backend.core.logger import get_logger
from dataclasses import dataclass
from typing import List

from llama_index.core.schema import TextNode
from llama_index.core.embeddings import BaseEmbedding

from backend.core.settings import settings

from pymilvus import (
    MilvusClient,
    FieldSchema, CollectionSchema, DataType,
)
from pymilvus.milvus_client.index import IndexParams, IndexParam

from backend.rag.retriever.bm25_manager import BM25Manager

logger = get_logger(__name__)


@dataclass
class IngestResult:
    index_name: str
    inserted_count: int
    duration_seconds: float
    status: str


class EnterpriseStore:
    def __init__(self, embed_model: BaseEmbedding):
        self.embed_model = embed_model
        self.collection_name = settings.milvus_collection_name
        self.dim = settings.vector_dims
        self.batch_size = 32

        self.client = MilvusClient(
            uri=f"http://{settings.milvus_host}:{settings.milvus_port}"
        )

        self._ensure_collection()
        self.client.load_collection(self.collection_name)

    def _ensure_collection(self):
        if self.client.has_collection(self.collection_name):
            logger.info(f"Milvus集合已存在，跳过创建 | {self.collection_name}")
            return

        # 1. 使用 client.create_schema() 创建空 schema
        schema = self.client.create_schema(
            enable_dynamic_field=False,
            description="Financial reports vector store"
        )

        # 2. 使用 add_field 逐个添加字段 (注意：sparse_vector 不需要加特殊参数)
        schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True, auto_id=True)
        schema.add_field(field_name="doc_id", datatype=DataType.VARCHAR, max_length=64)
        schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=self.dim)
        schema.add_field(field_name="sparse_vector", datatype=DataType.SPARSE_FLOAT_VECTOR)
        schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=65535, enable_analyzer=True)
        schema.add_field(field_name="file_name", datatype=DataType.VARCHAR, max_length=255)
        schema.add_field(field_name="company", datatype=DataType.VARCHAR, max_length=255)
        schema.add_field(field_name="year", datatype=DataType.VARCHAR, max_length=10)
        schema.add_field(field_name="page_numbers", datatype=DataType.VARCHAR, max_length=50)
        schema.add_field(field_name="hierarchy", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="type", datatype=DataType.VARCHAR, max_length=20)
        schema.add_field(field_name="caption", datatype=DataType.VARCHAR, max_length=512)

        
        # 4. 创建集合
        self.client.create_collection(
            collection_name=self.collection_name,
            schema=schema,
        )

        # 5. 创建索引
        self.client.create_index(
            collection_name=self.collection_name,
            index_params=IndexParams([
                IndexParam(field_name="vector", index_type="IVF_FLAT", index_name="dense_idx", metric_type="COSINE",
                           params={"nlist": 128}),
            ]),
        )
        self.client.create_index(
            collection_name=self.collection_name,
            index_params=IndexParams([
                IndexParam(field_name="sparse_vector", index_type="SPARSE_INVERTED_INDEX", index_name="sparse_idx",
                           metric_type="IP"),
            ]),
        )

        logger.info(f"Milvus集合已创建 | {self.collection_name} | dim={self.dim}")

    def _generate_deterministic_id(self, node: TextNode) -> str:
        meta = node.metadata
        file_name = meta.get("file_name", "unknown")
        page = meta.get("page_numbers", "0")
        hierarchy = meta.get("hierarchy", "root")
        unique = f"{file_name}_{page}_{hierarchy}_{node.text[:100]}"
        return hashlib.md5(unique.encode("utf-8")).hexdigest()

    def ingest_nodes(self, nodes: List[TextNode]) -> IngestResult:
        if not nodes:
            return IngestResult(self.collection_name, 0, 0.0, "SKIPPED: No nodes provided")

        start_time = time.time()
        logger.info(f"开始导入Milvus | 节点数: {len(nodes)}")

        texts = [node.text for node in nodes]
        all_embeddings = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i:i + self.batch_size]
            batch_embeddings = self.embed_model.get_text_embedding_batch(batch)
            all_embeddings.extend(batch_embeddings)

        bm25_mgr = BM25Manager.get_instance()
        bm25_mgr.fit_and_save(texts)
        sparse_vecs = bm25_mgr.encode_documents(texts)

        data = [
            {
                "doc_id": self._generate_deterministic_id(n),
                "vector": all_embeddings[i],
                "sparse_vector": sparse_vecs[i],
                "text": n.text,
                "file_name": n.metadata.get("file_name", ""),
                "company": n.metadata.get("company", ""),
                "year": n.metadata.get("year", ""),
                "page_numbers": n.metadata.get("page_numbers", ""),
                "hierarchy": n.metadata.get("hierarchy", ""),
                "type": n.metadata.get("type", "text"),
                "caption": n.metadata.get("caption", ""),
            }
            for i, n in enumerate(nodes)
        ]

        self.client.insert(collection_name=self.collection_name, data=data)
        self.client.flush(collection_name=self.collection_name)

        duration = time.time() - start_time
        logger.info(f"Milvus导入完成 | 集合: {self.collection_name} | 数量: {len(nodes)} | 耗时: {round(duration, 2)}s")

        return IngestResult(
            index_name=self.collection_name,
            inserted_count=len(nodes),
            duration_seconds=duration,
            status="SUCCESS",
        )
