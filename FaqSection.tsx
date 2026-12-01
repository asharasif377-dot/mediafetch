import { useState } from "react";
import { ChevronDown } from "lucide-react";

const FAQS = [
  {
    q: "Which platforms and content types are supported?",
    a: "MediaFetch supports publicly accessible links from YouTube (videos and Shorts), TikTok (public videos), Facebook (public videos and Reels), Instagram (public videos and Reels), Snapchat (public Spotlight content), and Pinterest (public video and image Pins). Private, login-gated, paywalled, or DRM-protected content is not supported.",
  },
  {
    q: "Where are downloaded files saved?",
    a: "MediaFetch uses your browser's native download manager. Files are saved to your configured Downloads folder on Windows, macOS, Linux, Android, or iOS.",
  },
  {
    q: "Why do downloads show a brief processing bar before saving?",
    a: "Many platforms deliver high-resolution video and audio as separate streams. MediaFetch queues your request, merges the original streams with FFmpeg using lossless stream copying, verifies the output resolution with FFprobe, and streams the verified file directly to your browser.",
  },
  {
    q: "Does MediaFetch upscale videos or store my downloads?",
    a: "No. MediaFetch only lists resolutions genuinely provided by the source platform and never upscales media. Temporary files are stored in isolated per-job folders and deleted automatically after expiration.",
  },
  {
    q: "What content am I permitted to download?",
    a: "You may only download content that you own, content for which you have explicit permission from the rights holder, or content released under a license that permits downloading.",
  },
] as const;

export function FaqSection() {
  const [openIndex, setOpenIndex] = useState<number | null>(0);

  return (
    <section
      id="faq"
      aria-labelledby="faq-heading"
      className="border-t border-neutral-200 bg-white py-14 dark:border-neutral-800 dark:bg-neutral-950"
    >
      <div className="mx-auto max-w-3xl px-4 sm:px-6">
        <h2
          id="faq-heading"
          className="text-xl font-semibold tracking-tight text-neutral-900 sm:text-2xl dark:text-white"
        >
          Frequently Asked Questions
        </h2>
        <p className="mt-1.5 text-sm text-neutral-600 dark:text-neutral-400">
          Common questions about formats, quality, privacy, and permitted use.
        </p>

        <div className="mt-6 divide-y divide-neutral-200 rounded-lg border border-neutral-200 dark:divide-neutral-800 dark:border-neutral-800">
          {FAQS.map((item, idx) => {
            const isOpen = openIndex === idx;
            return (
              <div key={item.q} className="bg-white dark:bg-neutral-900">
                <button
                  type="button"
                  onClick={() => setOpenIndex(isOpen ? null : idx)}
                  aria-expanded={isOpen}
                  className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-sm font-medium text-neutral-900 hover:bg-neutral-50 dark:text-white dark:hover:bg-neutral-800/60"
                >
                  <span>{item.q}</span>
                  <ChevronDown
                    className={`h-4 w-4 shrink-0 text-neutral-500 transition-transform ${
                      isOpen ? "rotate-180" : ""
                    }`}
                  />
                </button>
                {isOpen && (
                  <div className="px-5 pb-4 text-sm leading-relaxed text-neutral-600 dark:text-neutral-400">
                    {item.a}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
