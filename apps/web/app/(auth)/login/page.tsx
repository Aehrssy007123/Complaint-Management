import Link from "next/link";
import { Suspense } from "react";
import { LoginForm } from "@/features/auth/login-form";

export default function LoginPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm rounded-md border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-neutral-950">
        <div className="mb-6">
          <div className="mb-2 flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-accent" aria-hidden="true" />
            <span className="text-xs font-medium uppercase tracking-wider text-neutral-500">
              Shoption Operations
            </span>
          </div>
          <h1 className="text-lg font-semibold text-neutral-900 dark:text-neutral-100">
            Admin sign in
          </h1>
          <p className="mt-1 text-xs text-neutral-500 dark:text-neutral-400">
            Sign in to review and manage customer voice complaints.
          </p>
        </div>

        <Suspense fallback={<div className="text-xs text-neutral-500">Loading...</div>}>
          <LoginForm />
        </Suspense>

        <div className="mt-5 border-t border-neutral-200 pt-4 text-center dark:border-neutral-800">
          <Link
            href="/"
            className="text-xs text-neutral-600 underline-offset-4 hover:underline dark:text-neutral-400"
          >
            Back to Upload recording
          </Link>
        </div>
      </div>
    </main>
  );
}
