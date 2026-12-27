import type {
  AuthResponse,
  ChatAskResponse,
  DocumentDeleteResponse,
  DocumentListResponse,
  DocumentProcessResponse,
  DocumentUploadResponse,
  HealthResponse,
  LogoutResponse,
  UserProfile,
} from "./types";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

const TOKEN_STORAGE_KEY = "knowvia_auth_token_v1";

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors
  }
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function extractErrorMessage(body: unknown, fallback: string): string {
  if (body && typeof body === "object") {
    const detail = (body as { detail?: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string };
      if (first && typeof first.msg === "string") {
        return first.msg;
      }
    }
  }
  return fallback;
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  requiresAuth = true
): Promise<T> {
  const token = getAuthToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };
  if (requiresAuth && token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      cache: "no-store",
      headers,
    });
  } catch {
    throw new ApiError(
      `Cannot connect to the KNOWVIA AI backend at ${API_BASE_URL}. Please make sure the server is running.`,
      0
    );
  }

  let data: unknown = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      data = await response.json();
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    throw new ApiError(
      extractErrorMessage(
        data,
        `Request failed with status ${response.status}.`
      ),
      response.status
    );
  }

  return data as T;
}

// ---------------- Auth ----------------

export async function registerProfile(
  name: string,
  password: string
): Promise<AuthResponse> {
  return requestJson<AuthResponse>(
    "/auth/register",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, password }),
    },
    false
  );
}

export async function loginProfile(
  name: string,
  password: string
): Promise<AuthResponse> {
  return requestJson<AuthResponse>(
    "/auth/login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, password }),
    },
    false
  );
}

export async function getCurrentProfile(): Promise<UserProfile> {
  return requestJson<UserProfile>("/auth/me");
}

export async function logoutProfile(): Promise<LogoutResponse> {
  return requestJson<LogoutResponse>("/auth/logout", { method: "POST" });
}

// ---------------- System ----------------

export async function getHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", {}, false);
}

// ---------------- Documents ----------------

export async function getDocuments(): Promise<DocumentListResponse> {
  return requestJson<DocumentListResponse>("/documents");
}

export function uploadDocumentWithProgress(
  file: File,
  onProgress?: (percent: number) => void
): Promise<DocumentUploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}/documents/upload`);

    const token = getAuthToken();
    if (token) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        const pct = Math.min(100, Math.round((event.loaded / event.total) * 100));
        onProgress(pct);
      }
    };

    xhr.onload = () => {
      let data: unknown = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = null;
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data as DocumentUploadResponse);
      } else {
        reject(
          new ApiError(
            extractErrorMessage(
              data,
              `Upload failed with status ${xhr.status}.`
            ),
            xhr.status
          )
        );
      }
    };

    xhr.onerror = () => {
      reject(
        new ApiError(
          `Cannot connect to the KNOWVIA AI backend at ${API_BASE_URL}. Please make sure the server is running.`,
          0
        )
      );
    };

    xhr.onabort = () => {
      reject(new ApiError("Upload was cancelled.", 0));
    };

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

export async function processDocument(
  documentId: string
): Promise<DocumentProcessResponse> {
  return requestJson<DocumentProcessResponse>(
    `/documents/${encodeURIComponent(documentId)}/process`,
    { method: "POST" }
  );
}

export async function deleteDocument(
  documentId: string
): Promise<DocumentDeleteResponse> {
  return requestJson<DocumentDeleteResponse>(
    `/documents/${encodeURIComponent(documentId)}`,
    { method: "DELETE" }
  );
}

// ---------------- Chat ----------------

export async function askQuestion(question: string): Promise<ChatAskResponse> {
  return requestJson<ChatAskResponse>("/chat/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

// ---------------- Formatting ----------------

export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let idx = 0;
  while (value >= 1024 && idx < units.length - 1) {
    value /= 1024;
    idx += 1;
  }
  return `${value.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

export function formatRelativeDate(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
