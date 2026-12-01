const STEPS = [
  {
    number: "1",
    title: "Copy a public link",
    description:
      "Copy the URL of a public video, Short, Reel, Spotlight clip, or Pin that you own or have permission to download.",
  },
  {
    number: "2",
    title: "Paste and analyze",
    description:
      "Paste the URL into MediaFetch and click Analyze. We inspect the source and list only genuinely available formats and resolutions.",
  },
  {
    number: "3",
    title: "Select format and download",
    description:
      "Choose a Video, Audio, or Thumbnail option. MediaFetch prepares and verifies the file, then your browser saves it directly to your device.",
  },
] as const;

export function HowItWorks() {
  return (
    <section
      aria-labelledby="how-it-works-heading"
      className="border-t border-neutral-200 bg-neutral-50 py-14 dark:border-neutral-800 dark:bg-neutral-900/40"
    >
      <div className="mx-auto max-w-5xl px-4 sm:px-6">
        <h2
          id="how-it-works-heading"
          className="text-xl font-semibold tracking-tight text-neutral-900 sm:text-2xl dark:text-white"
        >
          How it works
        </h2>
        <p className="mt-1.5 text-sm text-neutral-600 dark:text-neutral-400">
          Three straightforward steps with no account or software installation required.
        </p>

        <ol className="mt-8 grid grid-cols-1 gap-5 md:grid-cols-3">
          {STEPS.map((step) => (
            <li
              key={step.number}
              className="rounded-lg border border-neutral-200 bg-white p-5 dark:border-neutral-800 dark:bg-neutral-900"
            >
              <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-blue-50 text-sm font-semibold text-blue-700 dark:bg-blue-950 dark:text-blue-300">
                {step.number}
              </span>
              <h3 className="mt-3.5 text-base font-semibold text-neutral-900 dark:text-white">
                {step.title}
              </h3>
              <p className="mt-1.5 text-sm leading-relaxed text-neutral-600 dark:text-neutral-400">
                {step.description}
              </p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
