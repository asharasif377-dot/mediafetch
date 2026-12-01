import { useRef, useState } from "react";
import { AlertCircle, ClipboardPaste, Loader2, RefreshCw, Search, X } from "lucide-react";
import { analyzeMediaUrl } from "../lib/api";
import type { ApiError, MediaAnalysisResponse } from "../types/media";
import { MediaResults } from "./MediaResults";

export function UrlAnalyzer() {
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [clipboardMsg, setClipboardMsg] = useState<string | null>(null);
  const [result, setResult] = useState<MediaAnalysisResponse | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const runAnalysis = async (targetUrl: string) => {
    const trimmed = targetUrl.trim();
    if (!trimmed) {
      setError({
        code: "INVALID_URL",
        message: "Please paste a public video or image URL to analyze.",
        retryable: false,
      });
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setError(null);
    setClipboardMsg(null);
    setResult(null);

    try {
      const data = await analyzeMediaUrl(trimmed, controller.signal);
      setResult(data);
    } catch (err) {
      const apiErr = err as ApiError;
      if (apiErr.code !== "ABORTED") {
        setError(apiErr);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    runAnalysis(url);
  };

  const handlePaste = async () => {
    setClipboardMsg(null);
    if (!navigator.clipboard || !navigator.clipboard.readText) {
      setClipboardMsg("Clipboard access is unavailable in this browser. Paste manually with Ctrl+V or Cmd+V.");
      return;
    }
    try {
      const text = await navigator.clipboard.readText();
      if (text && text.trim()) {
        setUrl(text.trim());
        setError(null);
      } else {
        setClipboardMsg("Your clipboard is empty.");
      }
    } catch {
      setClipboardMsg("Clipboard permission was denied. Paste the link manually into the box.");
    }
  };

  return (
    <div className="mx-auto w-full max-w-3xl">
      <form
        onSubmit={handleSubmit}
        className="rounded-lg border border-neutral-200 bg-white p-2 shadow-xs dark:border-neutral-800 dark:bg-neutral-900"
      >
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative flex flex-1 items-center">
            <label htmlFor="media-url-input" className="sr-only">
              Media URL
            </label>
            <input
              id="media-url-input"
              type="url"
              inputMode="url"
              autoComplete="off"
              spellCheck={false}
              value={url}
              onChange={(e) => {
                setUrl(e.target.value);
                if (error) setError(null);
              }}
              placeholder="Paste a public link from YouTube, TikTok, Instagram, Facebook, Snapchat, or Pinterest"
              className="h-12 w-full rounded-md bg-transparent pr-9 pl-3.5 text-sm text-neutral-900 placeholder:text-neutral-400 focus:outline-none sm:text-base dark:text-white dark:placeholder:text-neutral-500"
            />
            {url && !loading && (
              <button
                type="button"
                onClick={() => {
                  setUrl("");
                  setError(null);
                  setClipboardMsg(null);
                }}
                aria-label="Clear URL"
                className="absolute right-2 inline-flex h-7 w-7 items-center justify-center rounded text-neutral-400 hover:bg-neutral-100 hover:text-neutral-700 dark:hover:bg-neutral-800 dark:hover:text-neutral-200"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={handlePaste}
              disabled={loading}
              className="inline-flex h-11 flex-1 items-center justify-center gap-1.5 rounded-md border border-neutral-200 bg-neutral-50 px-3.5 text-sm font-medium text-neutral-700 transition-colors hover:bg-neutral-100 disabled:opacity-50 sm:flex-none dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200 dark:hover:bg-neutral-700"
            >
              <ClipboardPaste className="h-4 w-4" />
              <span>Paste</span>
            </button>

            <button
              type="submit"
              disabled={loading}
              className="inline-flex h-11 flex-1 items-center justify-center gap-2 rounded-md bg-blue-600 px-5 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-70 sm:flex-none"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Analyzing...</span>
                </>
              ) : (
                <>
                  <Search className="h-4 w-4" />
                  <span>Analyze</span>
                </>
              )}
            </button>
          </div>
        </div>
      </form>

      {clipboardMsg && (
        <p className="mt-2 text-xs text-neutral-600 dark:text-neutral-400" role="status">
          {clipboardMsg}
        </p>
      )}

      {loading && (
        <div
          aria-live="polite"
          className="mt-8 rounded-lg border border-neutral-200 bg-white p-5 dark:border-neutral-800 dark:bg-neutral-900"
        >
          <div className="flex items-center justify-between gap-3">
            <p className="text-sm font-medium text-neutral-700 dark:text-neutral-300">
              Retrieving available formats and metadata...
            </p>
            <button
              type="button"
              onClick={() => {
                abortRef.current?.abort();
                setLoading(false);
              }}
              className="text-xs font-medium text-neutral-500 underline hover:text-neutral-800 dark:text-neutral-400 dark:hover:text-neutral-200"
            >
              Cancel
            </button>
          </div>
          <div className="mt-4 flex animate-pulse flex-col gap-4 sm:flex-row">
            <div className="aspect-video w-full rounded-md bg-neutral-200 sm:w-56 dark:bg-neutral-800" />
            <div className="flex-1 space-y-3 py-1">
              <div className="h-4 w-24 rounded bg-neutral-200 dark:bg-neutral-800" />
              <div className="h-5 w-4/5 rounded bg-neutral-200 dark:bg-neutral-800" />
              <div className="h-4 w-1/3 rounded bg-neutral-200 dark:bg-neutral-800" />
            </div>
          </div>
        </div>
      )}

      {error && !loading && (
        <div
          role="alert"
          className="mt-6 flex flex-col justify-between gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800 sm:flex-row sm:items-center dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-200"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600 dark:text-red-400" />
            <p className="font-medium">{error.message}</p>
          </div>
          {error.retryable && (
            <button
              type="button"
              onClick={() => runAnalysis(url)}
              className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 dark:border-red-800 dark:bg-neutral-900 dark:text-red-200 dark:hover:bg-red-950"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          )}
        </div>
      )}

      {result && !loading && <MediaResults data={result} />}
    </div>
  );
}
