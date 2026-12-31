"use client";

export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-16 sm:px-6">
      <h1 className="text-4xl font-semibold">The investigation service isn&apos;t answering</h1>
      <p className="mt-2 text-muted">Nothing was lost. Check that the Python API is running, then try again.</p>
      <button onClick={retry} className="mt-4 rounded bg-ink px-4 py-2 text-sm font-medium text-panel">Try again</button>
    </main>
  );
}
