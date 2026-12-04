export default function PublicHomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center px-6 py-16">
      <div className="rounded-md border border-neutral-200 bg-white p-8 dark:border-neutral-800 dark:bg-neutral-950">
        <div className="mb-6 flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-accent" aria-hidden="true" />
          <span className="text-xs font-medium uppercase tracking-wider text-neutral-500">
            Shoption Operations
          </span>
        </div>
        <h1 className="text-xl font-semibold text-neutral-900 dark:text-neutral-100">
          Complaint Management Portal
        </h1>
        <p className="mt-2 text-sm text-neutral-600 dark:text-neutral-400">
          Voice complaint recording upload and operations triage workspace.
          Public upload and admin dashboard views will be enabled in Phase 6.
        </p>
      </div>
    </main>
  );
}
