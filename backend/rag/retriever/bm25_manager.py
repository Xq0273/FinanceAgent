import os
from pathlib import Path
from typing import List, Dict, Optional

from scipy.sparse import coo_array

from backend.core.logger import get_logger

logger = get_logger(__name__)

BM25_PARAMS_PATH = str(Path(__file__).resolve().parent.parent.parent.parent / "data" / "bm25_params.json")

import nltk
try:
    nltk.corpus.stopwords.words('english')
except LookupError:
    nltk.download('stopwords', quiet=True)
    nltk.corpus.stopwords.words('english')
try:
    nltk.data.find('tokenizers/punkt_tab')
except LookupError:
    nltk.download('punkt_tab', quiet=True)


import threading

class BM25Manager:
    _instance: "BM25Manager" = None
    _instance_lock = threading.Lock()
    _bm25 = None

    def __init__(self):
        self._bm25 = None
        self._ready = False
        self._load_lock = threading.Lock()

    @classmethod
    def get_instance(cls) -> "BM25Manager":
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @property
    def bm25(self):
        if not self._ready:
            with self._load_lock:
                if not self._ready:
                    self._load()
        return self._bm25

    @property
    def is_ready(self) -> bool:
        return self._ready

    def fit_and_save(self, corpus: List[str]) -> None:
        from milvus_model.sparse.bm25 import BM25EmbeddingFunction

        bm25 = BM25EmbeddingFunction()
        bm25.fit(corpus)
        bm25.save(BM25_PARAMS_PATH)
        self._bm25 = bm25
        logger.info(f"BM25 拟合完成 | 语料规模={len(corpus)} | 词汇表大小={bm25.dim}")

    def _load(self) -> None:
        if not os.path.exists(BM25_PARAMS_PATH):
            logger.warning(f"BM25 参数文件不存在，稀疏搜索将返回空")
            self._ready = True
            return
        from milvus_model.sparse.bm25 import BM25EmbeddingFunction

        bm25 = BM25EmbeddingFunction()
        bm25.load(BM25_PARAMS_PATH)
        self._bm25 = bm25
        self._ready = True
        logger.info(f"BM25 参数加载完成 | 词汇表大小={bm25.dim}")

    def encode_documents(self, texts: List[str]) -> List[Dict[int, float]]:
        from milvus_model.sparse.bm25 import BM25EmbeddingFunction

        if self._bm25 is None:
            bm25 = BM25EmbeddingFunction()
            bm25.fit(texts)
            self._bm25 = bm25
        sparse_vecs = self._bm25.encode_documents(texts)
        return [_sparse_to_dict(v) for v in sparse_vecs]

    def encode_query(self, text: str) -> Optional[Dict[int, float]]:
        bm25 = self.bm25
        if bm25 is None:
            return None
        result = bm25.encode_queries([text])
        if result.shape[0] == 0:
            return None
        return _sparse_to_dict(result[0])


def _sparse_to_dict(vec: coo_array) -> Dict[int, float]:
    if vec.nnz == 0:
        return {}
    dense = vec.toarray().flatten()
    indices = dense.nonzero()[0]
    return {int(i): float(dense[i]) for i in indices}
