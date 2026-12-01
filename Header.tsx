import { useState } from "react";
import { Download, Menu, Moon, Sun, X } from "lucide-react";
import { useTheme } from "./ThemeProvider";

interface HeaderProps {
  onNavigate: (path: string, hash?: string) => void;
}

export function Header({ onNavigate }: HeaderProps) {
  const { theme, toggleTheme } = useTheme();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const handleLink = (e: React.MouseEvent<HTMLAnchorElement>, path: string, hash?: string) => {
    e.preventDefault();
    setMobileMenuOpen(false);
    onNavigate(path, hash);
  };

  return (
    <header className="sticky top-0 z-40 border-b border-neutral-200 bg-white/95 backdrop-blur-xs dark:border-neutral-800 dark:bg-neutral-950/95">
      <div className="mx-auto flex h-15 max-w-5xl items-center justify-between px-4 sm:px-6">
        <a
          href="/"
          onClick={(e) => handleLink(e, "/")}
          className="flex items-center gap-2.5 text-neutral-900 dark:text-white"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-blue-600 text-white">
            <Download className="h-4 w-4" strokeWidth={2.5} />
          </span>
          <span className="text-lg font-semibold tracking-tight">MediaFetch</span>
        </a>

        <nav className="hidden items-center gap-6 text-sm font-medium text-neutral-600 md:flex dark:text-neutral-300">
          <a
            href="/"
            onClick={(e) => handleLink(e, "/")}
            className="transition-colors hover:text-blue-600 dark:hover:text-blue-400"
          >
            Home
          </a>
          <a
            href="/#supported-platforms"
            onClick={(e) => handleLink(e, "/", "supported-platforms")}
            className="transition-colors hover:text-blue-600 dark:hover:text-blue-400"
          >
            Supported Platforms
          </a>
          <a
            href="/#faq"
            onClick={(e) => handleLink(e, "/", "faq")}
            className="transition-colors hover:text-blue-600 dark:hover:text-blue-400"
          >
            FAQ
          </a>
        </nav>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-neutral-200 bg-white text-neutral-700 transition-colors hover:bg-neutral-100 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-200 dark:hover:bg-neutral-800"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>

          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            aria-expanded={mobileMenuOpen}
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-neutral-200 bg-white text-neutral-700 transition-colors hover:bg-neutral-100 md:hidden dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-200 dark:hover:bg-neutral-800"
          >
            {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileMenuOpen && (
        <div className="border-t border-neutral-200 bg-white px-4 py-3 md:hidden dark:border-neutral-800 dark:bg-neutral-950">
          <nav className="flex flex-col gap-1 text-sm font-medium text-neutral-700 dark:text-neutral-200">
            <a
              href="/"
              onClick={(e) => handleLink(e, "/")}
              className="rounded-md px-3 py-2 hover:bg-neutral-100 dark:hover:bg-neutral-900"
            >
              Home
            </a>
            <a
              href="/#supported-platforms"
              onClick={(e) => handleLink(e, "/", "supported-platforms")}
              className="rounded-md px-3 py-2 hover:bg-neutral-100 dark:hover:bg-neutral-900"
            >
              Supported Platforms
            </a>
            <a
              href="/#faq"
              onClick={(e) => handleLink(e, "/", "faq")}
              className="rounded-md px-3 py-2 hover:bg-neutral-100 dark:hover:bg-neutral-900"
            >
              FAQ
            </a>
          </nav>
        </div>
      )}
    </header>
  );
}
