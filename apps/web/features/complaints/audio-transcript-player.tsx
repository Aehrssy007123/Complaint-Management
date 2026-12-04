"use client";

import * as React from "react";
import WaveSurfer from "wavesurfer.js";
import { Pause, Play, Volume2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { apiClient, type ComplaintDetailResponse } from "@/lib/api-client";

function formatSeconds(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return "0:00";
  const mins = Math.floor(sec / 60);
  const secs = Math.floor(sec % 60);
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function AudioTranscriptPlayer({
  complaint,
}: {
  complaint: ComplaintDetailResponse;
}) {
  const containerRef = React.useRef<HTMLDivElement | null>(null);
  const audioRef = React.useRef<HTMLAudioElement | null>(null);
  const waveSurferRef = React.useRef<WaveSurfer | null>(null);

  const [isPlaying, setIsPlaying] = React.useState(false);
  const [currentTime, setCurrentTime] = React.useState(0);
  const [duration, setDuration] = React.useState(0);
  const [audioError, setAudioError] = React.useState<string | null>(null);
  const [showEnglish, setShowEnglish] = React.useState(false);

  const audioUrl = apiClient.getComplaintAudioUrl(complaint.id);

  React.useEffect(() => {
    const container = containerRef.current;
    const audioEl = audioRef.current;
    if (!container || !audioEl) return;

    setAudioError(null);
    const ws = WaveSurfer.create({
      container,
      media: audioEl,
      fetchParams: { credentials: "include" },
      waveColor: "#D1D5DB",
      progressColor: "#15803D",
      cursorColor: "#15803D",
      barWidth: 2,
      barGap: 1.5,
      barRadius: 2,
      height: 56,
      normalize: true,
    });

    ws.on("play", () => setIsPlaying(true));
    ws.on("pause", () => setIsPlaying(false));
    ws.on("finish", () => setIsPlaying(false));
    ws.on("timeupdate", (time) => setCurrentTime(time));
    ws.on("ready", (dur) => setDuration(dur));
    ws.on("error", () => {
      setAudioError("Could not decode or stream encrypted audio recording.");
    });

    waveSurferRef.current = ws;
    return () => {
      ws.destroy();
      waveSurferRef.current = null;
    };
  }, [audioUrl]);

  function togglePlay() {
    waveSurferRef.current?.playPause();
  }

  function seekToSegment(startSeconds: number) {
    const ws = waveSurferRef.current;
    if (!ws) return;
    ws.setTime(startSeconds);
    if (!ws.isPlaying()) {
      void ws.play();
    }
  }

  const segments = complaint.transcript_segments ?? [];
  const hasTranslation =
    Boolean(complaint.transcript_en) &&
    complaint.language !== "English" &&
    complaint.transcript_en !== complaint.transcript;

  return (
    <div className="space-y-4">
      <section className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Volume2 className="h-4 w-4 text-neutral-500" />
            <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Recording
            </h2>
          </div>
          <span className="text-xs text-neutral-500">{complaint.original_filename}</span>
        </div>

        <audio
          ref={audioRef}
          src={audioUrl}
          crossOrigin="use-credentials"
          preload="metadata"
          className="hidden"
        />

        <div
          ref={containerRef}
          className="w-full rounded border border-neutral-100 bg-neutral-50/70 px-2 py-2 dark:border-neutral-900 dark:bg-neutral-900/40"
        />

        {audioError ? (
          <p className="mt-2 text-xs text-red-600 dark:text-red-400">{audioError}</p>
        ) : null}

        <div className="mt-3 flex items-center justify-between">
          <Button type="button" variant="secondary" size="sm" onClick={togglePlay}>
            {isPlaying ? (
              <>
                <Pause className="h-3.5 w-3.5" />
                Pause
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" />
                Play
              </>
            )}
          </Button>
          <span className="font-mono text-xs text-neutral-500">
            {formatSeconds(currentTime)} / {formatSeconds(duration)}
          </span>
        </div>
      </section>

      <section className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Transcript
            </h2>
            {complaint.language ? <Badge>{complaint.language}</Badge> : null}
          </div>

          {hasTranslation ? (
            <div
              role="group"
              aria-label="Transcript language view"
              className="inline-flex rounded border border-neutral-200 p-0.5 text-xs dark:border-neutral-800"
            >
              <button
                type="button"
                onClick={() => setShowEnglish(false)}
                className={`rounded px-2 py-0.5 font-medium ${
                  !showEnglish
                    ? "bg-neutral-100 text-neutral-900 dark:bg-neutral-900 dark:text-neutral-100"
                    : "text-neutral-500 hover:text-neutral-900 dark:hover:text-neutral-100"
                }`}
              >
                Original
              </button>
              <button
                type="button"
                onClick={() => setShowEnglish(true)}
                className={`rounded px-2 py-0.5 font-medium ${
                  showEnglish
                    ? "bg-neutral-100 text-neutral-900 dark:bg-neutral-900 dark:text-neutral-100"
                    : "text-neutral-500 hover:text-neutral-900 dark:hover:text-neutral-100"
                }`}
              >
                English translation
              </button>
            </div>
          ) : null}
        </div>

        {showEnglish && complaint.transcript_en ? (
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-neutral-800 dark:text-neutral-200">
            {complaint.transcript_en}
          </p>
        ) : segments.length > 0 ? (
          <div className="space-y-1.5">
            {segments.map((seg, idx) => {
              const isActive =
                currentTime >= seg.start &&
                (currentTime <= seg.end || (idx === segments.length - 1 && isPlaying));
              return (
                <button
                  key={`${seg.start}-${idx}`}
                  type="button"
                  onClick={() => seekToSegment(seg.start)}
                  className={`flex w-full items-start gap-3 rounded border px-2.5 py-2 text-left text-sm transition-colors ${
                    isActive
                      ? "border-accent bg-accent-subtle text-neutral-950 dark:border-accent dark:bg-neutral-900 dark:text-neutral-50"
                      : "border-transparent hover:border-neutral-200 hover:bg-neutral-50 text-neutral-800 dark:text-neutral-200 dark:hover:border-neutral-800 dark:hover:bg-neutral-900/50"
                  }`}
                >
                  <span className="mt-0.5 shrink-0 font-mono text-[11px] text-neutral-500">
                    {formatSeconds(seg.start)}
                  </span>
                  <span className="leading-relaxed">{seg.text}</span>
                </button>
              );
            })}
          </div>
        ) : complaint.transcript ? (
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-neutral-800 dark:text-neutral-200">
            {complaint.transcript}
          </p>
        ) : (
          <p className="text-xs text-neutral-500">
            Transcript is not available yet for this recording.
          </p>
        )}
      </section>
    </div>
  );
}
