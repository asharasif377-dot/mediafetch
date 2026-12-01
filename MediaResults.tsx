import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Download,
  Film,
  Image as ImageIcon,
  Loader2,
  Music,
  User,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";
import type { ApiError, JobStatusResponse, MediaAnalysisResponse } from "../types/media";
import {
  cancelDownloadJob,
  createDownloadJob,
  formatFileSize,
  getDownloadUrl,
  getJobStatus,
} from "../lib/api";
import { PlatformBadgeIcon } from "./PlatformIcons";

type TabId = "video" | "audio" | "thumbnails";

interface MediaResultsProps {
  data: MediaAnalysisResponse;
}

interface ActiveJobState {
  rowKey: string;
  job: JobStatusResponse;
  autoTriggered?: boolean;
}

export function MediaResults({ data }: MediaResultsProps) {
  const defaultTab: TabId =
    data.video_formats.length > 0
      ? "video"
      : data.audio_formats.length > 0
      ? "audio"
      : "thumbnails";

  const [activeTab, setActiveTab] = useState<TabId>(defaultTab);
  const [activeJob, setActiveJob] = useState<ActiveJobState | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const stopPolling = () => {
    if (pollTimerRef.current !== null) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  useEffect(() => {
    return () => stopPolling();
  }, []);

  // Reset active job if new media analysis loads
  useEffect(() => {
    stopPolling();
    setActiveJob(null);
    setJobError(null);
    setActiveTab(defaultTab);
  }, [data.original_url, defaultTab]);

  const triggerNativeDownload = (token: string) => {
    const link = document.createElement("a");
    link.href = getDownloadUrl(token);
    link.setAttribute("download", "");
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const startJob = async (rowKey: string, formatToken: string) => {
    stopPolling();
    setJobError(null);

    try {
      const initial = await createDownloadJob(formatToken);
      setActiveJob({ rowKey, job: initial, autoTriggered: false });

      if (initial.status === "completed" && initial.download_token) {
        triggerNativeDownload(initial.download_token);
        setActiveJob({ rowKey, job: initial, autoTriggered: true });
        return;
      }

      pollTimerRef.current = window.setInterval(async () => {
        try {
          const updated = await getJobStatus(initial.job_id);
          setActiveJob((prev) => {
            const shouldTrigger =
              updated.status === "completed" &&
              Boolean(updated.download_token) &&
              !prev?.autoTriggered;
            if (shouldTrigger && updated.download_token) {
              triggerNativeDownload(updated.download_token);
            }
            return {
              rowKey,
              job: updated,
              autoTriggered: prev?.autoTriggered || shouldTrigger,
            };
          });

          if (
            updated.status === "completed" ||
            updated.status === "failed" ||
            updated.status === "cancelled"
          ) {
            stopPolling();
            if (updated.status === "failed") {
              setJobError(updated.error_message || "Processing failed. Please try again.");
            }
          }
        } catch (err) {
          stopPolling();
          const apiErr = err as ApiError;
          setJobError(apiErr.message || "Lost connection while checking job status.");
        }
      }, 900);
    } catch (err) {
      const apiErr = err as ApiError;
      setJobError(apiErr.message || "Unable to start download job.");
    }
  };

  const handleCancel = async () => {
    if (!activeJob) return;
    stopPolling();
    try {
      const cancelled = await cancelDownloadJob(activeJob.job.job_id);
      setActiveJob({ rowKey: activeJob.rowKey, job: cancelled });
    } catch {
      setActiveJob(null);
    }
  };

  const isJobRunning =
    activeJob !== null &&
    ["queued", "downloading", "merging", "verifying"].includes(activeJob.job.status);

  const tabs: {
    id: TabId;
    label: string;
    count: number;
    Icon: React.ComponentType<{ className?: string }>;
  }[] = [
    { id: "video", label: "Video", count: data.video_formats.length, Icon: Film },
    { id: "audio", label: "Audio", count: data.audio_formats.length, Icon: Music },
    { id: "thumbnails", label: "Thumbnail", count: data.thumbnails.length, Icon: ImageIcon },
  ];

  return (
    <section
      aria-label="Media analysis results"
      className="mt-8 overflow-hidden rounded-lg border border-neutral-200 bg-white shadow-xs dark:border-neutral-800 dark:bg-neutral-900"
    >
      {/* Media Header */}
      <div className="flex flex-col gap-5 border-b border-neutral-200 p-5 sm:flex-row sm:items-start dark:border-neutral-800">
        {data.thumbnail_url ? (
          <div className="relative aspect-video w-full shrink-0 overflow-hidden rounded-md border border-neutral-200 bg-neutral-100 sm:w-56 dark:border-neutral-800 dark:bg-neutral-800">
            <img
              src={data.thumbnail_url}
              alt={data.title}
              className="h-full w-full object-cover"
              loading="eager"
            />
            {data.duration_formatted && (
              <span className="absolute right-2 bottom-2 rounded bg-neutral-950/85 px-1.5 py-0.5 text-xs font-medium text-white">
                {data.duration_formatted}
              </span>
            )}
          </div>
        ) : null}

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 text-xs font-medium">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-neutral-200 bg-neutral-50 px-2.5 py-1 text-neutral-700 dark:border-neutral-700 dark:bg-neutral-800 dark:text-neutral-200">
              <PlatformBadgeIcon platform={data.platform} className="h-3.5 w-3.5" />
              {data.platform_display_name}
            </span>
            {data.media_type === "image" && (
              <span className="rounded-full bg-blue-50 px-2.5 py-1 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300">
                Image
              </span>
            )}
          </div>

          <h2 className="mt-2.5 break-words text-base font-semibold leading-snug text-neutral-900 sm:text-lg dark:text-white">
            {data.title}
          </h2>

          <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-neutral-600 dark:text-neutral-400">
            {data.creator && (
              <span className="inline-flex items-center gap-1.5">
                <User className="h-3.5 w-3.5" />
                {data.creator}
              </span>
            )}
            {data.duration_formatted && (
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5" />
                {data.duration_formatted}
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Active Job Progress / Status Banner */}
      {activeJob && (
        <div className="border-b border-neutral-200 bg-neutral-50 px-5 py-3.5 dark:border-neutral-800 dark:bg-neutral-950/70">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 font-medium text-neutral-800 dark:text-neutral-200">
              {isJobRunning && <Loader2 className="h-4 w-4 animate-spin text-blue-600" />}
              {activeJob.job.status === "completed" && (
                <CheckCircle2 className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
              )}
              <span>
                {activeJob.job.stage_message}
                {activeJob.job.status === "queued" && activeJob.job.queue_position
                  ? ` (Position #${activeJob.job.queue_position})`
                  : ""}
              </span>
            </div>

            <div className="flex items-center gap-3">
              {isJobRunning && (
                <>
                  <span className="tabular-nums text-neutral-600 dark:text-neutral-400">
                    {activeJob.job.progress}%
                  </span>
                  <button
                    type="button"
                    onClick={handleCancel}
                    className="inline-flex items-center gap-1 rounded border border-neutral-300 bg-white px-2 py-1 text-xs font-medium text-neutral-700 hover:bg-neutral-100 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-300 dark:hover:bg-neutral-800"
                  >
                    <X className="h-3 w-3" />
                    Cancel
                  </button>
                </>
              )}

              {activeJob.job.status === "completed" && activeJob.job.download_token && (
                <div className="flex flex-wrap items-center gap-2.5">
                  {activeJob.job.verified_width && activeJob.job.verified_height && (
                    <span className="rounded bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                      Verified {activeJob.job.verified_width}×{activeJob.job.verified_height}
                    </span>
                  )}
                  <a
                    href={getDownloadUrl(activeJob.job.download_token)}
                    download
                    className="inline-flex items-center gap-1.5 rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Save File
                  </a>
                </div>
              )}
            </div>
          </div>

          {isJobRunning && (
            <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-neutral-200 dark:bg-neutral-800">
              <div
                className="h-full bg-blue-600 transition-all duration-300"
                style={{ width: `${Math.max(4, activeJob.job.progress)}%` }}
              />
            </div>
          )}
        </div>
      )}

      {jobError && (
        <div
          role="alert"
          className="flex items-center gap-2 border-b border-red-200 bg-red-50 px-5 py-3 text-xs font-medium text-red-800 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-200"
        >
          <AlertCircle className="h-4 w-4 shrink-0 text-red-600 dark:text-red-400" />
          <span>{jobError}</span>
        </div>
      )}

      {/* Format Tabs */}
      <div
        role="tablist"
        aria-label="Available media formats"
        className="grid grid-cols-3 border-b border-neutral-200 bg-neutral-50 sm:flex sm:px-4 dark:border-neutral-800 dark:bg-neutral-950/50"
      >
        {tabs.map(({ id, label, count, Icon }) => {
          const isActive = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={isActive}
              onClick={() => setActiveTab(id)}
              className={`-mb-px inline-flex items-center justify-center gap-1.5 border-b-2 px-2 py-3 text-xs font-medium transition-colors sm:gap-2 sm:px-4 sm:text-sm ${
                isActive
                  ? "border-blue-600 text-blue-600 dark:border-blue-500 dark:text-blue-400"
                  : "border-transparent text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-200"
              }`}
            >
              <Icon className="h-3.5 w-3.5 shrink-0 sm:h-4 sm:w-4" />
              <span className="truncate">{label}</span>
              <span
                className={`rounded-full px-1.5 py-0.5 text-[11px] sm:text-xs ${
                  isActive
                    ? "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300"
                    : "bg-neutral-200/80 text-neutral-600 dark:bg-neutral-800 dark:text-neutral-400"
                }`}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {/* Tab Panels */}
      <div className="p-4 sm:p-5">
        {activeTab === "video" && (
          <div>
            {data.video_formats.length === 0 ? (
              <p className="py-6 text-center text-sm text-neutral-500 dark:text-neutral-400">
                No downloadable video streams were found for this link. Check the Thumbnail or Audio tabs.
              </p>
            ) : (
              <div className="divide-y divide-neutral-200 rounded-md border border-neutral-200 dark:divide-neutral-800 dark:border-neutral-800">
                {data.video_formats.map((fmt) => {
                  const rowKey = `video-${fmt.format_id}-${fmt.ext}`;
                  const thisRunning = isJobRunning && activeJob?.rowKey === rowKey;
                  return (
                    <div
                      key={rowKey}
                      className="flex flex-col justify-between gap-3 p-3.5 sm:flex-row sm:items-center"
                    >
                      <div className="flex flex-wrap items-center gap-2.5">
                        <span className="min-w-[92px] text-sm font-semibold text-neutral-900 dark:text-white">
                          {fmt.quality_label}
                        </span>
                        <span className="rounded bg-neutral-100 px-2 py-0.5 text-xs font-medium uppercase text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                          {fmt.ext}
                        </span>
                        {fmt.fps && (
                          <span className="text-xs text-neutral-500 dark:text-neutral-400">
                            {Math.round(fmt.fps)} fps
                          </span>
                        )}
                        <span className="inline-flex items-center gap-1 text-xs text-neutral-500 dark:text-neutral-400">
                          {fmt.has_audio ? (
                            <>
                              <Volume2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                              {fmt.needs_merge ? "Audio merged" : "With audio"}
                            </>
                          ) : (
                            <>
                              <VolumeX className="h-3.5 w-3.5 text-neutral-400" />
                              Video only
                            </>
                          )}
                        </span>
                        <span className="text-xs text-neutral-500 dark:text-neutral-400">
                          {formatFileSize(fmt.filesize, fmt.filesize_exact)}
                        </span>
                      </div>

                      <button
                        type="button"
                        disabled={isJobRunning}
                        onClick={() => startJob(rowKey, fmt.download_token)}
                        className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md bg-blue-600 px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {thisRunning ? (
                          <>
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            Processing...
                          </>
                        ) : (
                          <>
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </>
                        )}
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {activeTab === "audio" && (
          <div>
            {data.audio_formats.length === 0 ? (
              <p className="py-6 text-center text-sm text-neutral-500 dark:text-neutral-400">
                No audio streams are available for this link.
              </p>
            ) : (
              <div className="divide-y divide-neutral-200 rounded-md border border-neutral-200 dark:divide-neutral-800 dark:border-neutral-800">
                {data.audio_formats.map((fmt) => {
                  const rowKey = `audio-${fmt.format_id}-${fmt.ext}`;
                  const thisRunning = isJobRunning && activeJob?.rowKey === rowKey;
                  return (
                    <div
                      key={rowKey}
                      className="flex flex-col justify-between gap-3 p-3.5 sm:flex-row sm:items-center"
                    >
                      <div className="flex flex-wrap items-center gap-2.5">
                        <span className="text-sm font-semibold text-neutral-900 dark:text-white">
                          {fmt.quality_label}
                        </span>
                        <span className="rounded bg-neutral-100 px-2 py-0.5 text-xs font-medium uppercase text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300">
                          {fmt.ext}
                        </span>
                        <span className="text-xs text-neutral-500 dark:text-neutral-400">
                          {formatFileSize(fmt.filesize, fmt.filesize_exact)}
                        </span>
                      </div>

                      <button
                        type="button"
                        disabled={isJobRunning}
                        onClick={() => startJob(rowKey, fmt.download_token)}
                        className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md bg-blue-600 px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                      >
                        {thisRunning ? (
                          <>
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            Processing...
                          </>
                        ) : (
                          <>
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </>
                        )}
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {activeTab === "thumbnails" && (
          <div>
            {data.thumbnails.length === 0 ? (
              <p className="py-6 text-center text-sm text-neutral-500 dark:text-neutral-400">
                No thumbnails or images were found for this link.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {data.thumbnails.map((thumb) => (
                  <div
                    key={thumb.id}
                    className="flex flex-col overflow-hidden rounded-md border border-neutral-200 bg-neutral-50 dark:border-neutral-800 dark:bg-neutral-950/60"
                  >
                    <div className="aspect-video w-full overflow-hidden bg-neutral-200 dark:bg-neutral-800">
                      <img
                        src={thumb.preview_url}
                        alt={`${data.title} - ${thumb.resolution_label}`}
                        className="h-full w-full object-cover"
                        loading="lazy"
                      />
                    </div>
                    <div className="flex items-center justify-between gap-2 p-3">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-neutral-900 dark:text-white">
                          {thumb.resolution_label}
                        </p>
                        <p className="text-[11px] uppercase text-neutral-500 dark:text-neutral-400">
                          {thumb.ext}
                        </p>
                      </div>
                      <a
                        href={getDownloadUrl(thumb.download_token)}
                        download
                        className="inline-flex shrink-0 items-center gap-1 rounded-md border border-neutral-300 bg-white px-2.5 py-1.5 text-xs font-medium text-neutral-800 transition-colors hover:bg-neutral-100 dark:border-neutral-700 dark:bg-neutral-900 dark:text-neutral-100 dark:hover:bg-neutral-800"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Save
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <p className="mt-4 text-xs text-neutral-500 dark:text-neutral-400">
          Downloads use your browser&apos;s native download manager and save directly to your configured Downloads folder. Temporary files expire automatically after processing.
        </p>
      </div>
    </section>
  );
}
