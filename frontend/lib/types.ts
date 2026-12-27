export interface UserProfile {
  id: string;
  name: string;
  created_at: string;
}

export interface AuthResponse {
  token: string;
  user: UserProfile;
  message: string;
  notice: string | null;
}

export interface LogoutResponse {
  message: string;
}

export type DocumentStatus =
  | "uploaded"
  | "processing"
  | "processed"
  | "processed_with_warnings"
  | "failed";

export interface DocumentRecord {
  id: string;
  filename: string;
  file_size_bytes: number;
  page_count: number;
  chunk_count: number;
  status: DocumentStatus;
  status_message: string | null;
  empty_pages: number;
  scanned_pages: number;
  created_at: string;
}

export interface WorkspaceSummary {
  total_documents: number;
  processed_documents: number;
  total_pages: number;
  processed_pages: number;
  max_total_pages: number;
  remaining_pages: number;
  total_chunks: number;
  storage_bytes: number;
}

export interface DocumentListResponse {
  documents: DocumentRecord[];
  summary: WorkspaceSummary;
}

export interface DocumentUploadResponse {
  document: DocumentRecord;
  summary: WorkspaceSummary;
  message: string;
}

export interface DocumentProcessResponse {
  document: DocumentRecord;
  summary: WorkspaceSummary;
  chunks_created: number;
  warnings: string[];
  message: string;
}

export interface DocumentDeleteResponse {
  deleted_document_id: string;
  removed_vectors: number;
  summary: WorkspaceSummary;
  message: string;
}

export interface Citation {
  document_id: string;
  filename: string;
  page_number: number;
  snippet: string;
  score: number;
}

export interface ChatAskResponse {
  answer: string;
  sufficient_information: boolean;
  citations: Citation[];
  model: string;
  retrieved_chunks: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  sufficient_information?: boolean;
  citations?: Citation[];
  model?: string;
  retrieved_chunks?: number;
  isError?: boolean;
}

export interface OllamaHealth {
  available: boolean;
  model_available: boolean;
  base_url: string;
  configured_model: string;
  available_models: string[];
  error: string | null;
}

export interface VectorStoreHealth {
  ready: boolean;
  total_vectors: number;
  sqlite_chunks: number;
  consistent: boolean;
  index_path: string;
  error: string | null;
}

export interface EmbeddingHealth {
  model_name: string;
  loaded: boolean;
  dimension: number;
  error: string | null;
}

export interface StorageHealth {
  storage_dir: string;
  upload_dir: string;
  index_dir: string;
  database_path: string;
  database_size_bytes: number;
  uploads_size_bytes: number;
  index_size_bytes: number;
  total_size_bytes: number;
}

export interface HealthResponse {
  status: "healthy" | "degraded" | "unhealthy" | string;
  app_name: string;
  version: string;
  database_connected: boolean;
  database_error: string | null;
  total_users?: number;
  max_total_pages: number;
  max_file_size_mb: number;
  chunk_size_tokens: number;
  chunk_overlap_tokens: number;
  top_k_results: number;
  summary: WorkspaceSummary;
  ollama: OllamaHealth;
  vector_store: VectorStoreHealth;
  embeddings: EmbeddingHealth;
  storage: StorageHealth;
}
