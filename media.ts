export interface VideoFormat {
  format_id: string;
  quality_label: string;
  height: number | null;
  width: number | null;
  ext: string;
  fps: number | null;
  filesize: number | null;
  filesize_exact: boolean;
  has_audio: boolean;
  needs_merge: boolean;
  vcodec: string | null;
  acodec: string | null;
  download_token: string;
}

export interface AudioFormat {
  format_id: string;
  quality_label: string;
  bitrate_kbps: number | null;
  ext: string;
  filesize: number | null;
  filesize_exact: boolean;
  is_converted_mp3: boolean;
  download_token: string;
}

export interface ThumbnailFormat {
  id: string;
  resolution_label: string;
  width: number | null;
  height: number | null;
  ext: string;
  preview_url: string;
  download_token: string;
}

export interface MediaAnalysisResponse {
  platform: string;
  platform_display_name: string;
  title: string;
  creator: string | null;
  duration_seconds: number | null;
  duration_formatted: string | null;
  thumbnail_url: string | null;
  original_url: string;
  media_type: "video" | "image";
  video_formats: VideoFormat[];
  audio_formats: AudioFormat[];
  thumbnails: ThumbnailFormat[];
}

export type JobStatus =
  | "queued"
  | "downloading"
  | "merging"
  | "verifying"
  | "completed"
  | "failed"
  | "cancelled";

export interface JobStatusResponse {
  job_id: string;
  status: JobStatus;
  progress: number;
  stage_message: string;
  queue_position: number | null;
  verified_width: number | null;
  verified_height: number | null;
  verified_has_audio: boolean | null;
  filename: string | null;
  filesize: number | null;
  download_token: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface ApiError {
  code: string;
  message: string;
  retryable: boolean;
}
