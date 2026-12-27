"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  FileText,
  Info,
  Loader2,
  MessageSquareText,
  Play,
  RefreshCw,
  Send,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { useChat } from "@/components/ChatProvider";
import { StatusBadge } from "@/components/StatusBadge";
import {
  deleteDocument,
  formatBytes,
  getDocuments,
  processDocument,
  uploadDocumentWithProgress,
} from "@/lib/api";
import type { Citation, DocumentRecord, WorkspaceSummary } from "@/lib/types";

interface FeedbackBanner {
  type: "success" | "warning" | "error";
  title: string;
  message: string;
}

function CitationCard({ citation, index }: { citation: Citation; index: number }) {
  const scorePct = Math.max(0, Math.min(100, Math.round(citation.score * 100)));
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50/80 p-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="inline-flex h-4 w-4 shrink-0 items-center justify-center rounded bg-navy-800 text-[10px] font-semibold text-white">
            {index + 1}
          </span>
          <FileText className="h-3.5 w-3.5 shrink-0 text-navy-600" />
          <span className="truncate text-xs font-semibold text-navy-900">
            {citation.filename}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-[10px] font-medium text-brand-700 ring-1 ring-brand-200">
            <BookOpen className="h-3 w-3" />
            Page {citation.page_number}
          </span>
          <span className="text-[10px] text-slate-500">{scorePct}%</span>
        </div>
      </div>
      <p className="mt-1.5 text-[11px] leading-relaxed text-slate-600">
        &ldquo;{citation.snippet}&rdquo;
      </p>
    </div>
  );
}

export default function WorkspacePage() {
  const { notice, clearNotice } = useAuth();
  const { messages, sending, elapsedSeconds, sendQuestion, clearMessages } =
    useChat();

  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [summary, setSummary] = useState<WorkspaceSummary | null>(null);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const [dragging, setDragging] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [uploadStage, setUploadStage] = useState("");
  const [uploadProgress, setUploadProgress] = useState(0);

  const [processingId, setProcessingId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const [feedback, setFeedback] = useState<FeedbackBanner | null>(null);
  const [input, setInput] = useState("");

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const fetchDocuments = useCallback(async () => {
    setLoadingDocs(true);
    try {
      const res = await getDocuments();
      setDocuments(res.documents);
      setSummary(res.summary);
    } catch (err) {
      setFeedback({
        type: "error",
        title: "Unable to load documents",
        message:
          err instanceof Error
            ? err.message
            : "Could not connect to the backend.",
      });
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => {
    void fetchDocuments();
  }, [fetchDocuments]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const handleUploadAndProcess = async (file: File) => {
    setFeedback(null);

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setFeedback({
        type: "error",
        title: "Unsupported file type",
        message: "Only PDF files (.pdf) are supported.",
      });
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    setUploadStage(`Uploading "${file.name}"...`);

    try {
      const uploadRes = await uploadDocumentWithProgress(file, (pct) => {
        setUploadProgress(pct);
      });

      setDocuments((prev) => [uploadRes.document, ...prev]);
      setSummary(uploadRes.summary);

      setUploadStage(`Indexing "${uploadRes.document.filename}"...`);
      setProcessingId(uploadRes.document.id);

      try {
        const procRes = await processDocument(uploadRes.document.id);
        setDocuments((prev) =>
          prev.map((d) => (d.id === procRes.document.id ? procRes.document : d))
        );
        setSummary(procRes.summary);

        if (procRes.warnings.length > 0) {
          setFeedback({
            type: "warning",
            title: "Processed with warnings",
            message: `${procRes.message} ${procRes.warnings.join(" ")}`,
          });
        } else {
          setFeedback({
            type: "success",
            title: "Document ready",
            message: procRes.message,
          });
        }
      } catch (procErr) {
        await fetchDocuments();
        setFeedback({
          type: "error",
          title: "PDF processing failed",
          message:
            procErr instanceof Error
              ? procErr.message
              : "Could not process the uploaded PDF.",
        });
      } finally {
        setProcessingId(null);
      }
    } catch (uploadErr) {
      setFeedback({
        type: "error",
        title: "Upload failed",
        message:
          uploadErr instanceof Error
            ? uploadErr.message
            : "Could not upload the PDF.",
      });
    } finally {
      setUploading(false);
      setUploadProgress(0);
      setUploadStage("");
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) void handleUploadAndProcess(file);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (uploading || processingId) return;
    const file = e.dataTransfer.files?.[0];
    if (file) void handleUploadAndProcess(file);
  };

  const handleProcessExisting = async (doc: DocumentRecord) => {
    setFeedback(null);
    setProcessingId(doc.id);
    try {
      const res = await processDocument(doc.id);
      setDocuments((prev) =>
        prev.map((d) => (d.id === res.document.id ? res.document : d))
      );
      setSummary(res.summary);
      setFeedback({
        type: res.warnings.length > 0 ? "warning" : "success",
        title:
          res.warnings.length > 0
            ? "Processed with warnings"
            : "Processing complete",
        message:
          res.warnings.length > 0
            ? `${res.message} ${res.warnings.join(" ")}`
            : res.message,
      });
    } catch (err) {
      await fetchDocuments();
      setFeedback({
        type: "error",
        title: "Processing failed",
        message:
          err instanceof Error ? err.message : "Failed to process document.",
      });
    } finally {
      setProcessingId(null);
    }
  };

  const handleDelete = async (doc: DocumentRecord) => {
    setFeedback(null);
    setDeletingId(doc.id);
    try {
      const res = await deleteDocument(doc.id);
      setDocuments((prev) => prev.filter((d) => d.id !== doc.id));
      setSummary(res.summary);
      setConfirmDeleteId(null);
      setFeedback({
        type: "success",
        title: "Document deleted",
        message: res.message,
      });
    } catch (err) {
      setFeedback({
        type: "error",
        title: "Delete failed",
        message:
          err instanceof Error ? err.message : "Could not delete document.",
      });
    } finally {
      setDeletingId(null);
    }
  };

  const handleAskSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const question = input.trim();
    if (!question || sending) return;
    setInput("");
    await sendQuestion(question);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void handleAskSubmit();
    }
  };

  const maxPages = summary?.max_total_pages ?? 100;
  const usedPages = summary?.total_pages ?? 0;
  const remainingPages = summary?.remaining_pages ?? maxPages;
  const usagePct = Math.min(100, Math.round((usedPages / maxPages) * 100));
  const processedDocs = summary?.processed_documents ?? 0;

  return (
    <div className="flex flex-col gap-4">
      {/* Common-name registration notice */}
      {notice && (
        <div className="flex items-start gap-2.5 rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-xs text-brand-800">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
          <p className="flex-1 leading-relaxed">{notice}</p>
          <button
            type="button"
            onClick={clearNotice}
            className="shrink-0 font-medium underline underline-offset-2 hover:text-brand-900"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Feedback Banner */}
      {feedback && (
        <div
          className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-xs ${
            feedback.type === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : feedback.type === "warning"
              ? "border-amber-200 bg-amber-50 text-amber-800"
              : "border-rose-200 bg-rose-50 text-rose-800"
          }`}
        >
          {feedback.type === "success" && (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
          )}
          {feedback.type === "warning" && (
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          )}
          {feedback.type === "error" && (
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          )}
          <div className="flex-1">
            <span className="font-semibold">{feedback.title}: </span>
            <span>{feedback.message}</span>
          </div>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            className="shrink-0 font-medium underline underline-offset-2 opacity-80 hover:opacity-100"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Unified Single-Page Split Workspace: Documents + Chat */}
      <div className="grid grid-cols-1 gap-4 lg:h-[calc(100vh-6.25rem)] lg:min-h-[580px] lg:grid-cols-12">
        {/* LEFT COLUMN: Upload + Your Private Documents + Delete */}
        <section className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm lg:col-span-5 lg:overflow-hidden">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h1 className="text-sm font-semibold text-navy-900">
                Your Documents ({documents.length})
              </h1>
              <p className="text-[11px] text-slate-500">
                {usedPages} / {maxPages} pages used · {processedDocs} ready
              </p>
            </div>
            <button
              type="button"
              onClick={() => void fetchDocuments()}
              disabled={loadingDocs}
              title="Refresh documents"
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-medium text-slate-600 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${loadingDocs ? "animate-spin" : ""}`}
              />
              Refresh
            </button>
          </div>

          {/* Capacity progress bar */}
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className={`h-full rounded-full transition-all ${
                usagePct >= 90
                  ? "bg-rose-500"
                  : usagePct >= 70
                  ? "bg-amber-500"
                  : "bg-brand-600"
              }`}
              style={{ width: `${usagePct}%` }}
            />
          </div>

          {/* Compact Upload Dropzone */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              if (!uploading && !processingId) setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            className={`rounded-xl border-2 border-dashed p-4 text-center transition-colors ${
              dragging
                ? "border-brand-500 bg-brand-50/70"
                : "border-slate-200 bg-slate-50/60 hover:border-brand-400"
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,application/pdf"
              onChange={handleFileChange}
              disabled={uploading || Boolean(processingId)}
              className="hidden"
              id="workspace-pdf-input"
            />

            {uploading ? (
              <div className="space-y-2 text-left">
                <div className="flex items-center justify-between gap-2 text-xs font-medium text-slate-700">
                  <span className="flex items-center gap-1.5 truncate">
                    <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-brand-600" />
                    <span className="truncate">{uploadStage}</span>
                  </span>
                  <span className="shrink-0">{uploadProgress}%</span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-brand-600 transition-all"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-2 sm:flex-row sm:justify-between sm:text-left">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                    <UploadCloud className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="text-xs font-semibold text-navy-900">
                      Upload PDF
                    </p>
                    <p className="text-[11px] text-slate-500">
                      Text-based PDFs · {remainingPages} page(s) left
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={remainingPages <= 0 || Boolean(processingId)}
                  className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-medium text-white shadow-sm hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                >
                  <UploadCloud className="h-3.5 w-3.5" />
                  {remainingPages <= 0 ? "Limit Full" : "Choose PDF"}
                </button>
              </div>
            )}
          </div>

          {/* Document List (scrollable inside panel) */}
          <div className="flex-1 space-y-2 overflow-y-auto pr-1">
            {loadingDocs ? (
              <div className="flex items-center justify-center gap-2 py-10 text-xs text-slate-500">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading your documents...
              </div>
            ) : documents.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-200 px-4 py-10 text-center">
                <FileText className="h-7 w-7 text-slate-300" />
                <p className="mt-2 text-xs font-medium text-slate-700">
                  No documents in your profile yet
                </p>
                <p className="mt-0.5 text-[11px] text-slate-500">
                  Upload a PDF above to start asking private questions.
                </p>
              </div>
            ) : (
              documents.map((doc) => {
                const isBusy =
                  processingId === doc.id || deletingId === doc.id;
                const canProcess =
                  doc.status === "uploaded" || doc.status === "failed";
                const isConfirming = confirmDeleteId === doc.id;

                return (
                  <div
                    key={doc.id}
                    className="rounded-lg border border-slate-200 bg-white p-3 transition-colors hover:border-slate-300"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex min-w-0 items-start gap-2">
                        <FileText className="mt-0.5 h-4 w-4 shrink-0 text-navy-600" />
                        <div className="min-w-0">
                          <p className="truncate text-xs font-semibold text-slate-900">
                            {doc.filename}
                          </p>
                          <p className="mt-0.5 text-[11px] text-slate-500">
                            {doc.page_count} page(s) · {doc.chunk_count} chunk(s) ·{" "}
                            {formatBytes(doc.file_size_bytes)}
                          </p>
                        </div>
                      </div>
                      <StatusBadge
                        status={
                          processingId === doc.id ? "processing" : doc.status
                        }
                      />
                    </div>

                    {doc.status_message && (
                      <p
                        className={`mt-2 text-[11px] leading-snug ${
                          doc.status === "failed"
                            ? "text-rose-600"
                            : doc.status === "processed_with_warnings"
                            ? "text-amber-700"
                            : "text-slate-500"
                        }`}
                      >
                        {doc.status_message}
                      </p>
                    )}

                    {/* Inline actions: Process/Retry + Delete right on the same page */}
                    <div className="mt-2.5 flex items-center justify-end gap-2 border-t border-slate-100 pt-2">
                      {canProcess && (
                        <button
                          type="button"
                          onClick={() => void handleProcessExisting(doc)}
                          disabled={isBusy || uploading}
                          className="inline-flex items-center gap-1 rounded-md border border-brand-200 bg-brand-50 px-2.5 py-1 text-[11px] font-medium text-brand-700 hover:bg-brand-100 disabled:opacity-50"
                        >
                          {processingId === doc.id ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            <Play className="h-3 w-3" />
                          )}
                          {doc.status === "failed" ? "Retry" : "Process"}
                        </button>
                      )}

                      {isConfirming ? (
                        <>
                          <button
                            type="button"
                            onClick={() => void handleDelete(doc)}
                            disabled={deletingId === doc.id}
                            className="inline-flex items-center gap-1 rounded-md bg-rose-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-rose-700 disabled:opacity-60"
                          >
                            {deletingId === doc.id && (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            )}
                            Confirm Delete
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            disabled={deletingId === doc.id}
                            className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                          >
                            Cancel
                          </button>
                        </>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(doc.id)}
                          disabled={isBusy}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-50"
                        >
                          <Trash2 className="h-3 w-3" />
                          Delete
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </section>

        {/* RIGHT COLUMN: Ask KNOWVIA Chat */}
        <section className="flex min-h-[480px] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm lg:col-span-7 lg:min-h-0">
          {/* Chat Header */}
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
            <div className="flex items-center gap-2">
              <MessageSquareText className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-navy-900">
                Ask KNOWVIA
              </h2>
            </div>
            <button
              type="button"
              onClick={clearMessages}
              disabled={messages.length === 0 || sending}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Trash2 className="h-3 w-3" />
              Clear Chat
            </button>
          </div>

          {/* Message Feed */}
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {messages.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center px-4 py-10 text-center">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-navy-900 text-white shadow-sm">
                  <MessageSquareText className="h-5 w-5" />
                </div>
                <h3 className="mt-3 text-sm font-semibold text-navy-900">
                  Ask anything about your documents
                </h3>
                <p className="mt-1 max-w-sm text-xs leading-relaxed text-slate-500">
                  {processedDocs > 0
                    ? `Your profile has ${processedDocs} indexed document(s). Answers include exact PDF filenames and page numbers.`
                    : "Upload and process a PDF on the left to start asking private questions."}
                </p>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex ${
                    msg.role === "user" ? "justify-end" : "justify-start"
                  }`}
                >
                  {msg.role === "user" ? (
                    <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-navy-800 px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm sm:max-w-[78%]">
                      <p className="whitespace-pre-wrap">{msg.content}</p>
                    </div>
                  ) : msg.isError ? (
                    <div className="max-w-[92%] rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
                      <div className="flex items-start gap-2">
                        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                        <div>
                          <p className="font-semibold text-rose-900">
                            Unable to generate response
                          </p>
                          <p className="mt-0.5 whitespace-pre-wrap leading-relaxed">
                            {msg.content}
                          </p>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="w-full max-w-[94%] space-y-2.5 sm:max-w-[88%]">
                      <div
                        className={`rounded-2xl rounded-tl-sm border px-4 py-3 shadow-sm ${
                          msg.sufficient_information === false
                            ? "border-amber-200 bg-amber-50/70"
                            : "border-slate-200 bg-white"
                        }`}
                      >
                        <div className="mb-1.5 flex items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold text-navy-900">
                            KNOWVIA AI
                          </span>
                          {msg.model && (
                            <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                              {msg.model}
                            </span>
                          )}
                        </div>
                        <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800">
                          {msg.content}
                        </p>
                      </div>

                      {msg.citations && msg.citations.length > 0 && (
                        <div className="space-y-1.5 pl-1">
                          <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                            Sources ({msg.citations.length})
                          </div>
                          <div className="grid grid-cols-1 gap-1.5">
                            {msg.citations.map((citation, idx) => (
                              <CitationCard
                                key={`${msg.id}-c-${idx}`}
                                citation={citation}
                                index={idx}
                              />
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}

            {sending && (
              <div className="flex justify-start">
                <div className="inline-flex items-center gap-2 rounded-2xl rounded-tl-sm border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs font-medium text-slate-600">
                  <Loader2 className="h-4 w-4 animate-spin text-brand-600" />
                  <span>
                    Generating answer from your documents...
                    {elapsedSeconds > 0 ? ` (${elapsedSeconds}s)` : ""}
                  </span>
                </div>
              </div>
            )}

            <div ref={bottomRef} />
          </div>

          {/* Input Box */}
          <form
            onSubmit={(e) => void handleAskSubmit(e)}
            className="border-t border-slate-200 bg-slate-50/70 p-3"
          >
            <div className="flex items-end gap-2">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask a question about your PDFs... (Enter to send, Shift+Enter for new line)"
                rows={2}
                disabled={sending}
                className="flex-1 resize-none rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/20 disabled:bg-slate-100"
              />
              <button
                type="submit"
                disabled={sending || !input.trim()}
                className="inline-flex h-[46px] shrink-0 items-center gap-1.5 rounded-lg bg-brand-600 px-4 text-sm font-medium text-white shadow-sm hover:bg-brand-700 disabled:cursor-not-allowed disabled:bg-slate-300"
              >
                {sending ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Send className="h-4 w-4" />
                )}
                <span className="hidden sm:inline">Send</span>
              </button>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
