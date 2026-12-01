import { Download } from "lucide-react";

interface FooterProps {
  onNavigate: (path: string, hash?: string) => void;
}

export function Footer({ onNavigate }: FooterProps) {
  const handleLink = (e: React.MouseEvent<HTMLAnchorElement>, path: string, hash?: string) => {
    e.preventDefault();
    onNavigate(path, hash);
  };

  return (
    <footer className="border-t border-neutral-200 bg-neutral-50 dark:border-neutral-800 dark:bg-neutral-950">
      <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <div className="flex flex-col justify-between gap-8 sm:flex-row sm:items-start">
          <div className="max-w-sm">
            <a
              href="/"
              onClick={(e) => handleLink(e, "/")}
              className="inline-flex items-center gap-2 text-neutral-900 dark:text-white"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-md bg-blue-600 text-white">
                <Download className="h-3.5 w-3.5" strokeWidth={2.5} />
              </span>
              <span className="text-base font-semibold tracking-tight">MediaFetch</span>
            </a>
            <p className="mt-3 text-sm leading-relaxed text-neutral-600 dark:text-neutral-400">
              Clean media analysis and native downloads for public content you own or have permission to save.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-8 text-sm">
            <div>
              <h3 className="font-semibold text-neutral-900 dark:text-white">Navigation</h3>
              <ul className="mt-3 space-y-2 text-neutral-600 dark:text-neutral-400">
                <li>
                  <a href="/" onClick={(e) => handleLink(e, "/")} className="hover:text-blue-600 dark:hover:text-blue-400">
                    Home
                  </a>
                </li>
                <li>
                  <a href="/#supported-platforms" onClick={(e) => handleLink(e, "/", "supported-platforms")} className="hover:text-blue-600 dark:hover:text-blue-400">
                    Supported Platforms
                  </a>
                </li>
                <li>
                  <a href="/#faq" onClick={(e) => handleLink(e, "/", "faq")} className="hover:text-blue-600 dark:hover:text-blue-400">
                    FAQ
                  </a>
                </li>
              </ul>
            </div>

            <div>
              <h3 className="font-semibold text-neutral-900 dark:text-white">Legal</h3>
              <ul className="mt-3 space-y-2 text-neutral-600 dark:text-neutral-400">
                <li>
                  <a href="/privacy" onClick={(e) => handleLink(e, "/privacy")} className="hover:text-blue-600 dark:hover:text-blue-400">
                    Privacy Policy
                  </a>
                </li>
                <li>
                  <a href="/terms" onClick={(e) => handleLink(e, "/terms")} className="hover:text-blue-600 dark:hover:text-blue-400">
                    Terms of Service
                  </a>
                </li>
                <li>
                  <a href="/copyright" onClick={(e) => handleLink(e, "/copyright")} className="hover:text-blue-600 dark:hover:text-blue-400">
                    Copyright &amp; Permitted Use
                  </a>
                </li>
              </ul>
            </div>
          </div>
        </div>

        <div className="mt-8 border-t border-neutral-200 pt-6 text-xs text-neutral-500 dark:border-neutral-800 dark:text-neutral-400">
          <p>
            &copy; 2026 MediaFetch. MediaFetch is an independent utility and is not affiliated with YouTube, TikTok, Facebook, Instagram, Snapchat, or Pinterest. Users are responsible for complying with applicable copyright laws and platform terms.
          </p>
        </div>
      </div>
    </footer>
  );
}
