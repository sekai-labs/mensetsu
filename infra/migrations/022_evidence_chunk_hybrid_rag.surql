-- Hybrid RAG evidence chunks: BM25 full-text + HNSW local ONNX vector index.
DEFINE ANALYZER IF NOT EXISTS evidence_bm25_analyzer TOKENIZERS blank, class, camel, punct FILTERS lowercase, ascii;

DEFINE TABLE IF NOT EXISTS evidence_chunk SCHEMAFULL;
DEFINE FIELD OVERWRITE workspace_id ON TABLE evidence_chunk TYPE string;
DEFINE FIELD OVERWRITE run_id ON TABLE evidence_chunk TYPE option<string>;
DEFINE FIELD OVERWRITE source_id ON TABLE evidence_chunk TYPE option<string>;
DEFINE FIELD OVERWRITE artifact_id ON TABLE evidence_chunk TYPE option<string>;
DEFINE FIELD OVERWRITE title ON TABLE evidence_chunk TYPE option<string>;
DEFINE FIELD OVERWRITE content ON TABLE evidence_chunk TYPE string;
DEFINE FIELD OVERWRITE embedding ON TABLE evidence_chunk TYPE array<float>;
DEFINE FIELD OVERWRITE metadata ON TABLE evidence_chunk TYPE option<object>;
DEFINE FIELD OVERWRITE created_at ON TABLE evidence_chunk TYPE datetime DEFAULT time::now();

DEFINE INDEX IF NOT EXISTS idx_evidence_chunk_workspace ON TABLE evidence_chunk COLUMNS workspace_id;
DEFINE INDEX IF NOT EXISTS idx_evidence_chunk_bm25 ON TABLE evidence_chunk FIELDS content FULLTEXT ANALYZER evidence_bm25_analyzer BM25;
DEFINE INDEX IF NOT EXISTS idx_evidence_chunk_hnsw ON TABLE evidence_chunk FIELDS embedding HNSW DIMENSION 384 DIST COSINE;
