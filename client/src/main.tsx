import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import { AuthProvider } from "./hooks/useAuth";
import { ThemeProvider } from "./hooks/useTheme";
import { ToastProvider } from "./hooks/useToast";
import { LanguageProvider } from "./hooks/useLanguage";
import { ErrorBoundary } from "./components/ErrorBoundary";
import "./index.css";

// After an update of the site, a tab opened earlier asks for page files that no longer exist: load the
// new version. Once a minute at most, so a real problem shows the error page instead of a reload loop.
window.addEventListener("vite:preloadError", () => {
  const last = Number(sessionStorage.getItem("reloaded_at") ?? 0);
  if (Date.now() - last < 60_000) return;
  sessionStorage.setItem("reloaded_at", String(Date.now()));
  window.location.reload();
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <ThemeProvider>
        <LanguageProvider>
          <ToastProvider>
            <AuthProvider>
              <ErrorBoundary>
                <App />
              </ErrorBoundary>
            </AuthProvider>
          </ToastProvider>
        </LanguageProvider>
      </ThemeProvider>
    </BrowserRouter>
  </StrictMode>,
);
