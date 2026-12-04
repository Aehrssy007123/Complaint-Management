import Link from "next/link";

export default function ComplaintDetailPlaceholderPage({
  params,
}: {
  params: { id: string };
}) {
  return (
    <div className="space-y-4">
      <Link
        href="/complaints"
        className="text-xs font-medium text-neutral-600 hover:underline dark:text-neutral-400"
      >
        Back to Complaints
      </Link>
      <div className="rounded-md border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-neutral-950">
        <h1 className="text-lg font-semibold">Complaint detail</h1>
        <p className="mt-1 font-mono text-xs text-neutral-500">{params.id}</p>
        <p className="mt-3 text-xs text-neutral-600 dark:text-neutral-400">
          Waveform audio player, click-to-seek transcript, status history, and admin corrections
          will be implemented in Phase 7.
        </p>
      </div>
    </div>
  );
}
