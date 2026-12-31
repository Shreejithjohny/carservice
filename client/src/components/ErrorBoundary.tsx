import { Component, type ReactNode } from "react";

/** Shows a way out instead of a blank page when a page crashes or can't be downloaded. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="mx-auto mt-24 max-w-md space-y-4 p-6 text-center">
        <h1 className="text-xl font-bold">This page could not be shown</h1>
        <p className="text-sm text-zinc-500">Check your internet connection, then load it again.</p>
        <button type="button" onClick={() => window.location.reload()} className="rounded-2xl bg-brand px-6 py-3 font-semibold text-white">
          Reload
        </button>
      </div>
    );
  }
}
