"""
GrantLens ChromaDB Vector RAG Service Layer.

Manages persistent/ephemeral ChromaDB vector storage, deterministic fallback
embeddings when offline, PyMuPDF semantic chunking of master solicitation PDFs,
and RAG citation retrieval + Gemini/extractive answer synthesis.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

try:
    import pymupdf as fitz
except ImportError:
    import fitz  # type: ignore

from api_schemas import CitationNodeSchema
from gemini_service import GeminiAuditService

logger = logging.getLogger("grantlens.chroma_service")


class DeterministicHashEmbeddingFunction(EmbeddingFunction[Documents]):
    """
    Lightweight, offline-safe L2-normalized token hashing embedding function.
    Used in tests or when CHROMA_USE_DETERMINISTIC_EMBEDDING is enabled / ONNX
    runtime is unavailable.
    """

    def __init__(self, dim: int = 256) -> None:
        self.dim = max(32, int(dim))

    def __call__(self, input: Documents) -> Embeddings:  # noqa: A002
        vectors: Embeddings = []
        for text in input:
            vec = [0.0] * self.dim
            tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
            if not tokens:
                vec[0] = 1.0
                vectors.append(vec)
                continue

            # Unigrams + bigrams for better semantic phrase recall
            features = list(tokens) + [
                f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)
            ]
            for feat in features:
                digest = hashlib.sha256(feat.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self.dim
                sign = 1.0 if (digest[4] & 1) == 0 else -1.0
                vec[idx] += sign

            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors

    @staticmethod
    def name() -> str:
        return "grantlens-hashing"

    def get_config(self) -> Dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: Dict[str, Any]) -> "DeterministicHashEmbeddingFunction":
        return DeterministicHashEmbeddingFunction(dim=int(config.get("dim", 256)))


class ChromaRAGService:
    """
    Core vector storage and retrieval-augmented generation engine for GrantLens.
    Maintains both the master solicitation collection (`solicitations_master`)
    and the rubric rules collection (`solicitation_rules`) used by SectionRubricScorer.
    """

    def __init__(
        self,
        storage_dir: Optional[str] = None,
        chroma_client: Optional[Any] = None,
        collection_name: str = "solicitations_master",
        rules_collection_name: str = "solicitation_rules",
        embedding_function: Optional[Any] = None,
    ) -> None:
        self.storage_dir = storage_dir or os.getenv(
            "CHROMADB_STORAGE_PATH", "./storage/chromadb"
        )
        if chroma_client is not None:
            self.client = chroma_client
        else:
            os.makedirs(self.storage_dir, exist_ok=True)
            self.client = chromadb.PersistentClient(path=self.storage_dir)

        self.collection_name = collection_name
        self.rules_collection_name = rules_collection_name

        use_deterministic = os.getenv(
            "CHROMA_USE_DETERMINISTIC_EMBEDDING", "false"
        ).strip().lower() in ("1", "true", "yes")
        if embedding_function is None and use_deterministic:
            embedding_function = DeterministicHashEmbeddingFunction()

        self.embedding_function = embedding_function
        self.collection = self._get_or_create_collection(
            name=self.collection_name,
            description="Agency guidelines and master solicitations",
            embedding_function=embedding_function,
        )
        self.rules_collection = self._get_or_create_collection(
            name=self.rules_collection_name,
            description="Indexed solicitation rules for calibrated 0-100 rubric scoring",
            embedding_function=embedding_function,
        )
        self.gemini_service = GeminiAuditService()

    def _get_or_create_collection(
        self,
        *,
        name: str,
        description: str,
        embedding_function: Optional[Any],
    ) -> Any:
        metadata = {"hnsw:space": "cosine", "description": description}
        if embedding_function is not None:
            return self.client.get_or_create_collection(
                name=name,
                metadata=metadata,
                embedding_function=embedding_function,
            )
        try:
            return self.client.get_or_create_collection(name=name, metadata=metadata)
        except Exception as exc:
            logger.warning(
                "Default Chroma embedding initialization failed (%s); falling back to DeterministicHashEmbeddingFunction.",
                exc,
            )
            fallback_ef = DeterministicHashEmbeddingFunction()
            self.embedding_function = fallback_ef
            return self.client.get_or_create_collection(
                name=name,
                metadata=metadata,
                embedding_function=fallback_ef,
            )

    def index_pdf_document(
        self,
        solicitation_id: uuid.UUID,
        document_id: uuid.UUID,
        pdf_path: str,
        title: str,
        funding_agency: str,
        solicitation_code: Optional[str] = None,
        is_master: bool = True,
        max_chunk_chars: int = 600,
        overlap_chars: int = 100,
    ) -> int:
        """
        Extract text from a PDF page-by-page using PyMuPDF, split into overlapping
        chunks, and upsert into both `solicitations_master` and `solicitation_rules`.
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF artifact does not exist at path: {pdf_path}")

        resolved_code = (solicitation_code or funding_agency or "SOLICITATION").strip()
        ids: List[str] = []
        documents: List[str] = []
        metadatas: List[Dict[str, Any]] = []

        with fitz.open(pdf_path) as doc:
            page_count = len(doc)
            for page_idx in range(page_count):
                page_num = page_idx + 1
                page_text = doc[page_idx].get_text("text").strip()
                if not page_text:
                    continue

                cleaned_text = re.sub(r"\n\s*\n+", "\n\n", page_text)
                paragraphs = [p.strip() for p in cleaned_text.split("\n\n") if p.strip()]

                current_chunk = ""
                chunk_index = 0

                def _append_chunk(text_val: str, c_idx: int) -> None:
                    chunk_id = f"{solicitation_id}_{page_num}_{c_idx}"
                    ids.append(chunk_id)
                    documents.append(text_val)
                    metadatas.append(
                        {
                            "solicitation_id": str(solicitation_id),
                            "solicitation_code": resolved_code,
                            "document_id": str(document_id),
                            "page": int(page_num),
                            "chunk_idx": int(c_idx),
                            "title": title,
                            "agency": funding_agency,
                            "source": f"{funding_agency} ({title})",
                            "rule_id": f"{resolved_code}-P{page_num}-C{c_idx}",
                            "is_master": bool(is_master),
                        }
                    )

                for para in paragraphs:
                    if len(current_chunk) + len(para) <= max_chunk_chars:
                        current_chunk = f"{current_chunk} {para}".strip()
                    else:
                        if current_chunk:
                            _append_chunk(current_chunk, chunk_index)
                            chunk_index += 1
                            if overlap_chars > 0 and len(current_chunk) > overlap_chars:
                                current_chunk = f"{current_chunk[-overlap_chars:]} {para}".strip()
                            else:
                                current_chunk = para
                        else:
                            current_chunk = para

                if current_chunk:
                    _append_chunk(current_chunk, chunk_index)

        if ids:
            self.collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
            if self.rules_collection is not self.collection:
                self.rules_collection.upsert(
                    ids=ids, documents=documents, metadatas=metadatas
                )
            logger.info(
                "[ChromaDB] Indexed %d chunks from '%s' (%s) across %d pages.",
                len(ids),
                title,
                funding_agency,
                page_count,
            )

        return len(ids)

    def retrieve_relevant_citations(
        self,
        solicitation_id: uuid.UUID,
        question: str,
        top_k: int = 5,
    ) -> List[CitationNodeSchema]:
        """Semantic cosine search against ChromaDB returning traceable citations."""
        total = self.get_chunk_count()
        if total == 0:
            return []

        n_results = min(max(1, int(top_k)), total)
        query_results = self.collection.query(
            query_texts=[question],
            n_results=n_results,
            where={"solicitation_id": str(solicitation_id)},
            include=["documents", "metadatas", "distances"],
        )

        docs = (query_results.get("documents") or [[]])[0]
        if not docs:
            query_results = self.collection.query(
                query_texts=[question],
                n_results=n_results,
                include=["documents", "metadatas", "distances"],
            )
            docs = (query_results.get("documents") or [[]])[0]

        metas = (query_results.get("metadatas") or [[]])[0]
        distances = (query_results.get("distances") or [[]])[0]

        citations: List[CitationNodeSchema] = []
        for idx, doc_text in enumerate(docs):
            meta = metas[idx] if idx < len(metas) and isinstance(metas[idx], dict) else {}
            dist = distances[idx] if idx < len(distances) else None
            relevance = (
                round(max(0.0, min(1.0, 1.0 - (float(dist) / 2.0))), 3)
                if dist is not None
                else 0.92
            )
            source_doc = str(
                meta.get("title")
                or meta.get("agency")
                or "Agency Solicitation Guideline"
            )
            page_num = int(meta.get("page", 1))
            citations.append(
                CitationNodeSchema(
                    source_document=source_doc,
                    page_number=page_num,
                    chunk_text=doc_text,
                    section=meta.get("section") or f"Guideline Page {page_num}",
                    relevance_score=relevance,
                )
            )
        return citations

    async def generate_rag_answer(
        self,
        solicitation_id: uuid.UUID,
        question: str,
        citations: List[CitationNodeSchema],
    ) -> Tuple[str, str, float]:
        """Synthesize a compliance answer grounded in retrieved ChromaDB citations."""
        if not citations:
            return (
                f"No specific guideline text in solicitation {solicitation_id} matched the query '{question}'. "
                "Please ensure the official agency guidelines PDF has been indexed.",
                "grantlens-deterministic-retrieval",
                0.50,
            )

        context_blocks = [
            f"[Source: {c.source_document} | Page {c.page_number}]\n{c.chunk_text}"
            for c in citations
        ]
        formatted_context = "\n\n---\n\n".join(context_blocks)

        if self.gemini_service.client:
            prompt = (
                "You are the GrantLens Regulatory Compliance AI for federal research grants.\n"
                "Answer concisely and cite specific page numbers from the context below.\n\n"
                f"QUESTION:\n{question}\n\n"
                f"AGENCY GUIDELINE CONTEXT:\n{formatted_context}\n"
            )
            try:
                response = self.gemini_service.client.models.generate_content(
                    model=self.gemini_service.model_name,
                    contents=prompt,
                )
                if response.text and response.text.strip():
                    return response.text.strip(), self.gemini_service.model_name, 0.96
            except Exception as exc:
                logger.warning(
                    "[ChromaDB RAG] Gemini synthesis failed (%s); using extractive fallback.",
                    exc,
                )

        primary = citations[0]
        sentences = [s.strip() for s in primary.chunk_text.split(".") if len(s.strip()) > 15]
        top_evidence = sentences[0] if sentences else primary.chunk_text[:200]
        answer = (
            f"According to {primary.source_document} (Page {primary.page_number}): "
            f'"{top_evidence}." Compliance reviewers verify adherence to this solicitation requirement.'
        )
        return (
            answer,
            f"{self.gemini_service.model_name} (Extractive Citation Fallback)",
            0.92,
        )

    def get_chunk_count(self) -> int:
        try:
            return int(self.collection.count())
        except Exception:
            return 0


chroma_rag_service = ChromaRAGService()
