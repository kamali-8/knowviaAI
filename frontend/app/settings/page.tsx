"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Cpu,
  Database,
  HardDrive,
  Info,
  Loader2,
  RefreshCw,
  Server,
  XCircle,
} from "lucide-react";
import { API_BASE_URL, formatBytes, getHealth } from "@/lib/api";
import type { HealthResponse } from "@/lib/types";

export default function SettingsPage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHealth = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(
        err instanceof Error
          ? err.message
          : "Unable to connect to the backend API."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-navy-900">
            Settings &amp; System Status
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Live configuration, Ollama model availability, and local storage details.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadHealth()}
          disabled={loading}
          className="inline-flex items-center gap-2 self-start rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 disabled:opacity-60"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Check Status
        </button>
      </div>

      {/* Connection error */}
      {error && (
        <div className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
          <div>
            <p className="font-medium">Backend Disconnected</p>
            <p className="mt-0.5 text-xs text-rose-700">{error}</p>
          </div>
        </div>
      )}

      {loading && !health ? (
        <div className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white p-12 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          Checking system status...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Application & Backend */}
          <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div className="flex items-center gap-2">
                <Server className="h-4 w-4 text-navy-600" />
                <h2 className="text-base font-semibold text-navy-900">
                  Backend &amp; Application
                </h2>
              </div>
              <StatusPill
                ok={Boolean(health)}
                okLabel="Connected"
                badLabel="Offline"
              />
            </div>
            <div className="divide-y divide-slate-100 px-5 text-sm">
              <InfoRow
                label="Application"
                value={health?.app_name ?? "KNOWVIA AI"}
              />
              <InfoRow
                label="Version"
                value={health ? `v${health.version}` : "Unavailable"}
              />
              <InfoRow label="Backend URL" value={API_BASE_URL} mono />
              <InfoRow
                label="Overall Health"
                value={health ? health.status.toUpperCase() : "OFFLINE"}
              />
              <InfoRow
                label="Workspace Page Limit"
                value={
                  health ? `${health.max_total_pages} pages` : "100 pages (default)"
                }
              />
              <InfoRow
                label="Max Upload Size"
                value={health ? `${health.max_file_size_mb} MB` : "—"}
              />
              <InfoRow
                label="Chunking Configuration"
                value={
                  health
                    ? `~${health.chunk_size_tokens} tokens / ~${health.chunk_overlap_tokens} overlap`
                    : "—"
                }
              />
              <InfoRow
                label="Retrieval Top-K"
                value={health ? `${health.top_k_results} chunks` : "—"}
              />
            </div>
          </section>

          {/* Ollama LLM */}
          <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div className="flex items-center gap-2">
                <Cpu className="h-4 w-4 text-navy-600" />
                <h2 className="text-base font-semibold text-navy-900">
                  Local LLM (Ollama)
                </h2>
              </div>
              <StatusPill
                ok={Boolean(
                  health?.ollama.available && health?.ollama.model_available
                )}
                okLabel="Ready"
                badLabel={
                  health?.ollama.available ? "Model Missing" : "Unavailable"
                }
              />
            </div>
            <div className="divide-y divide-slate-100 px-5 text-sm">
              <InfoRow
                label="Configured Model"
                value={health?.ollama.configured_model ?? "—"}
                mono
              />
              <InfoRow
                label="Ollama Base URL"
                value={health?.ollama.base_url ?? "—"}
                mono
              />
              <InfoRow
                label="Server Reachable"
                value={health?.ollama.available ? "Yes" : "No"}
              />
              <InfoRow
                label="Model Installed"
                value={health?.ollama.model_available ? "Yes" : "No"}
              />
              <div className="py-3.5">
                <span className="text-xs font-medium text-slate-500">
                  Detected Installed Models
                </span>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {health?.ollama.available_models &&
                  health.ollama.available_models.length > 0 ? (
                    health.ollama.available_models.map((name) => (
                      <span
                        key={name}
                        className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700"
                      >
                        {name}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-400">
                      No models detected
                    </span>
                  )}
                </div>
              </div>
              {health?.ollama.error && (
                <div className="py-3.5">
                  <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                    <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                    <span>{health.ollama.error}</span>
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Embeddings & FAISS */}
          <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div className="flex items-center gap-2">
                <Database className="h-4 w-4 text-navy-600" />
                <h2 className="text-base font-semibold text-navy-900">
                  Embeddings &amp; FAISS Index
                </h2>
              </div>
              <StatusPill
                ok={Boolean(
                  health?.vector_store.ready && health?.vector_store.consistent
                )}
                okLabel="Synced"
                badLabel="Attention"
              />
            </div>
            <div className="divide-y divide-slate-100 px-5 text-sm">
              <InfoRow
                label="Embedding Model"
                value={health?.embeddings.model_name ?? "all-MiniLM-L6-v2"}
                mono
              />
              <InfoRow
                label="Model State"
                value={
                  health?.embeddings.loaded
                    ? "Loaded in memory"
                    : "Lazy-loaded on first use"
                }
              />
              <InfoRow
                label="Vector Dimension"
                value={health ? String(health.embeddings.dimension) : "384"}
              />
              <InfoRow
                label="FAISS Vectors"
                value={health ? String(health.vector_store.total_vectors) : "—"}
              />
              <InfoRow
                label="SQLite Chunks"
                value={health ? String(health.vector_store.sqlite_chunks) : "—"}
              />
              <InfoRow
                label="Index Path"
                value={health?.vector_store.index_path ?? "—"}
                mono
              />
              {health?.vector_store.error && (
                <div className="py-3.5 text-xs text-rose-600">
                  {health.vector_store.error}
                </div>
              )}
            </div>
          </section>

          {/* Local Storage */}
          <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div className="flex items-center gap-2">
                <HardDrive className="h-4 w-4 text-navy-600" />
                <h2 className="text-base font-semibold text-navy-900">
                  Local Storage
                </h2>
              </div>
              <span className="text-xs font-medium text-slate-600">
                {health ? formatBytes(health.storage.total_size_bytes) : "—"} total
              </span>
            </div>
            <div className="divide-y divide-slate-100 px-5 text-sm">
              <InfoRow
                label="Storage Directory"
                value={health?.storage.storage_dir ?? "—"}
                mono
              />
              <InfoRow
                label="Uploaded PDFs"
                value={
                  health ? formatBytes(health.storage.uploads_size_bytes) : "—"
                }
              />
              <InfoRow
                label="SQLite Database"
                value={
                  health
                    ? formatBytes(health.storage.database_size_bytes)
                    : "—"
                }
              />
              <InfoRow
                label="FAISS Index Size"
                value={
                  health ? formatBytes(health.storage.index_size_bytes) : "—"
                }
              />
              <InfoRow
                label="Database Path"
                value={health?.storage.database_path ?? "—"}
                mono
              />
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function StatusPill({
  ok,
  okLabel,
  badLabel,
}: {
  ok: boolean;
  okLabel: string;
  badLabel: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        ok
          ? "border-emerald-200 bg-emerald-50 text-emerald-700"
          : "border-rose-200 bg-rose-50 text-rose-700"
      }`}
    >
      {ok ? (
        <CheckCircle2 className="h-3.5 w-3.5" />
      ) : (
        <XCircle className="h-3.5 w-3.5" />
      )}
      {ok ? okLabel : badLabel}
    </span>
  );
}

function InfoRow({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 py-3">
      <span className="shrink-0 text-xs font-medium text-slate-500">
        {label}
      </span>
      <span
        className={`break-all text-right text-xs text-slate-800 ${
          mono ? "font-mono" : "font-medium"
        }`}
      >
        {value}
      </span>
    </div>
  );
}
