export function PrivacyPage() {
  return (
    <article className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <h1 className="text-2xl font-bold tracking-tight text-neutral-900 sm:text-3xl dark:text-white">
        Privacy Policy
      </h1>
      <p className="mt-2 text-sm text-neutral-500 dark:text-neutral-400">Effective Date: November 2026</p>
      <div className="mt-8 space-y-6 text-sm leading-relaxed text-neutral-700 dark:text-neutral-300">
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">1. Information We Process</h2>
          <p className="mt-2">
            When you submit a public URL to MediaFetch, our server temporarily processes that URL to retrieve available media formats and prepare your selected file. MediaFetch does not require accounts, sign-ins, or personal profiles.
          </p>
        </section>
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">2. Temporary Files and Metadata Caching</h2>
          <p className="mt-2">
            MediaFetch never permanently stores downloaded media. Temporary per-job files created during stream merging or conversion are automatically deleted after a short expiration window or upon cancellation. Public metadata may be cached briefly in memory to avoid duplicate requests.
          </p>
        </section>
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">3. Rate Limiting and Local Preferences</h2>
          <p className="mt-2">
            Client IP addresses are used transiently in memory for sliding-window rate limiting and service protection. Browser local storage is used solely to remember your light/dark theme preference.
          </p>
        </section>
      </div>
    </article>
  );
}

export function TermsPage() {
  return (
    <article className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <h1 className="text-2xl font-bold tracking-tight text-neutral-900 sm:text-3xl dark:text-white">
        Terms of Service
      </h1>
      <p className="mt-2 text-sm text-neutral-500 dark:text-neutral-400">Effective Date: November 2026</p>
      <div className="mt-8 space-y-6 text-sm leading-relaxed text-neutral-700 dark:text-neutral-300">
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">1. Acceptable Use</h2>
          <p className="mt-2">
            MediaFetch is a technical utility for analyzing and downloading publicly accessible media that you own, have permission from the rights holder to download, or are otherwise legally permitted to save.
          </p>
        </section>
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">2. Platform Availability and Restrictions</h2>
          <p className="mt-2">
            Third-party platforms regularly change their technical delivery and access policies. MediaFetch does not guarantee uninterrupted extraction for any specific platform or URL, and will never bypass DRM, paywalls, private account restrictions, or authentication gates.
          </p>
        </section>
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">3. Service Limits</h2>
          <p className="mt-2">
            To maintain fair access on shared infrastructure, MediaFetch enforces rate limits, queue bounds, maximum duration limits, and maximum file size limits.
          </p>
        </section>
      </div>
    </article>
  );
}

export function CopyrightPage() {
  return (
    <article className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <h1 className="text-2xl font-bold tracking-tight text-neutral-900 sm:text-3xl dark:text-white">
        Copyright &amp; Permitted Use Policy
      </h1>
      <p className="mt-2 text-sm text-neutral-500 dark:text-neutral-400">Effective Date: November 2026</p>
      <div className="mt-8 space-y-6 text-sm leading-relaxed text-neutral-700 dark:text-neutral-300">
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">1. Permitted Content Only</h2>
          <p className="mt-2">
            Use MediaFetch strictly for media you created and own, public-domain content, content under permissive licenses (such as Creative Commons), or content for which you hold explicit permission from the copyright owner.
          </p>
        </section>
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">2. Respect for Technical Controls</h2>
          <p className="mt-2">
            MediaFetch does not circumvent DRM, login walls, private account protections, or paywalls.
          </p>
        </section>
        <section>
          <h2 className="text-base font-semibold text-neutral-900 dark:text-white">3. No Hosting of Third-Party Media</h2>
          <p className="mt-2">
            MediaFetch does not host, index, or archive third-party media libraries. Temporary files are processed transiently at the user&apos;s request and deleted automatically.
          </p>
        </section>
      </div>
    </article>
  );
}
