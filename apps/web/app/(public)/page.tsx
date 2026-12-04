import Link from "next/link";
import { UploadForm } from "@/features/upload/upload-form";

export default function PublicUploadPage() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-neutral-200 bg-white dark:border-neutral-800 dark:bg-neutral-950">
        <div className="mx-auto flex h-14 max-w-4xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-accent" aria-hidden="true" />
            <span className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Shoption
            </span>
            <span className="text-xs text-neutral-400">/</span>
            <span className="text-xs text-neutral-600 dark:text-neutral-400">
              Complaint Intake
            </span>
          </div>
          <Link
            href="/complaints"
            className="text-xs font-medium text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100"
          >
            Admin dashboard
          </Link>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-xl flex-1 flex-col justify-center px-4 py-12 sm:px-6">
        <div className="rounded-md border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-neutral-950">
          <h1 className="text-lg font-semibold text-neutral-900 dark:text-neutral-100">
            Upload recording
          </h1>
          <p className="mt-1 text-xs text-neutral-600 dark:text-neutral-400">
            Submit a customer or dealer voice complaint recording for review by the Shoption support team.
          </p>
          <div className="mt-5">
            <UploadForm />
          </div>
        </div>
      </main>
    </div>
  );
}
