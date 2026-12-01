import { useEffect, useState } from "react";
import { ThemeProvider } from "./components/ThemeProvider";
import { Header } from "./components/Header";
import { Footer } from "./components/Footer";
import { UrlAnalyzer } from "./components/UrlAnalyzer";
import { SUPPORTED_PLATFORMS } from "./components/PlatformIcons";
import { HowItWorks } from "./components/HowItWorks";
import { FaqSection } from "./components/FaqSection";
import { CopyrightPage, PrivacyPage, TermsPage } from "./components/LegalPages";

function HomePage() {
  return (
    <>
      <section className="bg-white pt-12 pb-14 sm:pt-16 sm:pb-16 dark:bg-neutral-950">
        <div className="mx-auto max-w-5xl px-4 sm:px-6">
          <div className="mx-auto max-w-2xl text-center">
            <h1 className="text-3xl font-bold tracking-tight text-neutral-900 sm:text-4xl dark:text-white">
              Download Your Favorite Videos
            </h1>
            <p className="mt-3 text-sm leading-relaxed text-neutral-600 sm:text-base dark:text-neutral-400">
              Paste a public link to inspect genuinely available video resolutions, audio tracks, and thumbnails, then download in original quality.
            </p>
          </div>

          <div className="mt-8">
            <UrlAnalyzer />
          </div>

          <div id="supported-platforms" className="mt-12 scroll-mt-20">
            <p className="text-center text-xs font-semibold uppercase tracking-wider text-neutral-500 dark:text-neutral-400">
              Supported Platforms (Public Content Only)
            </p>
            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {SUPPORTED_PLATFORMS.map(({ id, name, note, colorClass, Icon }) => (
                <div
                  key={id}
                  className="flex flex-col items-center rounded-lg border border-neutral-200 bg-neutral-50/70 px-3 py-3.5 text-center dark:border-neutral-800 dark:bg-neutral-900/60"
                >
                  <Icon className={`h-5 w-5 ${colorClass}`} />
                  <span className="mt-2 text-xs font-semibold text-neutral-900 dark:text-white">
                    {name}
                  </span>
                  <span className="mt-0.5 text-[11px] text-neutral-500 dark:text-neutral-400">
                    {note}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <HowItWorks />
      <FaqSection />
    </>
  );
}

export default function App() {
  const [pathname, setPathname] = useState<string>(() => window.location.pathname || "/");

  useEffect(() => {
    const onPopState = () => setPathname(window.location.pathname || "/");
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const navigate = (path: string, hash?: string) => {
    const targetUrl = hash ? `${path}#${hash}` : path;
    if (window.location.pathname !== path || hash) {
      window.history.pushState({}, "", targetUrl);
      setPathname(path);
    }
    if (hash) {
      window.setTimeout(() => {
        document.getElementById(hash)?.scrollIntoView({ behavior: "smooth" });
      }, 30);
    } else {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  let content = <HomePage />;
  if (pathname === "/privacy") content = <PrivacyPage />;
  else if (pathname === "/terms") content = <TermsPage />;
  else if (pathname === "/copyright") content = <CopyrightPage />;

  return (
    <ThemeProvider>
      <div className="flex min-h-screen flex-col">
        <Header onNavigate={navigate} />
        <main className="flex-1">{content}</main>
        <Footer onNavigate={navigate} />
      </div>
    </ThemeProvider>
  );
}
