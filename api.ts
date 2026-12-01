import type { ApiError, JobStatusResponse, MediaAnalysisResponse } from "../types/media";

// Same-origin requests by default (single Render Web Service)
const API_BASE = "";

export function getDownloadUrl(token: string): string {
  return `${API_BASE}/api/download/${encodeURIComponent(token)}`;
}

export function formatFileSize(bytes: number | null, exact: boolean): string {
  if (!bytes || bytes <= 0) return "Size unavailable";
  const units = ["B", "KB", "MB", "GB"];
  let value = bytes;
  let unitIdx = 0;
  while (value >= 1024 && unitIdx < units.length - 1) {
    value /= 1024;
    unitIdx++;
  }
  const formatted = `${value >= 100 ? value.toFixed(0) : value.toFixed(1)} ${units[unitIdx]}`;
  return exact ? formatted : `~${formatted} (est.)`;
}

async function parseError(response: Response, fallbackMsg: string): Promise<ApiError> {
  let parsed: Partial<ApiError> | null = null;
  try {
    parsed = await response.json();
  } catch {
    parsed = null;
  }
  return {
    code: parsed?.code || `HTTP_${response.status}`,
    message: parsed?.message || fallbackMsg,
    retryable: parsed?.retryable ?? response.status >= 500,
  };
}

export async function analyzeMediaUrl(
  url: string,
  signal?: AbortSignal
): Promise<MediaAnalysisResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ url }),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw { code: "ABORTED", message: "Request cancelled.", retryable: true } satisfies ApiError;
    }
    throw {
      code: "NETWORK_ERROR",
      message: "Unable to reach the MediaFetch server. Please check your connection and try again.",
      retryable: true,
    } satisfies ApiError;
  }

  if (!response.ok) {
    throw await parseError(
      response,
      "We could not analyze this link. Please check the URL and try again."
    );
  }
  return (await response.json()) as MediaAnalysisResponse;
}

export async function createDownloadJob(token: string): Promise<JobStatusResponse> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/jobs`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ token }),
    });
  } catch {
    throw {
      code: "NETWORK_ERROR",
      message: "Could not start the download job due to a network error.",
      retryable: true,
    } satisfies ApiError;
  }

  if (!response.ok) {
    throw await parseError(response, "Unable to queue the download right now.");
  }
  return (await response.json()) as JobStatusResponse;
}

export async function getJobStatus(jobId: string): Promise<JobStatusResponse> {
  const response = await fetch(`${API_BASE}/api/jobs/${encodeURIComponent(jobId)}`, {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) {
    throw await parseError(response, "Could not retrieve job status.");
  }
  return (await response.json()) as JobStatusResponse;
}

export async function cancelDownloadJob(jobId: string): Promise<JobStatusResponse> {
  const response = await fetch(`${API_BASE}/api/jobs/${encodeURIComponent(jobId)}`, {
    method: "DELETE",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw await parseError(response, "Could not cancel the download.");
  }
  return (await response.json()) as JobStatusResponse;
}
