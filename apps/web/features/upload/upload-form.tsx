"use client";

import * as React from "react";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, FileAudio, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useToast } from "@/components/providers";
import { ApiError, apiClient, type ComplaintUploadResponse } from "@/lib/api-client";

const ACCEPTED_AUDIO_EXTENSIONS = ".wav,.mp3,.m4a,.ogg,.webm,.flac";

export function UploadForm() {
  const { pushToast } = useToast();
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  const [selectedFile, setSelectedFile] = React.useState<File | null>(null);
  const [customerName, setCustomerName] = React.useState("");
  const [customerPhone, setCustomerPhone] = React.useState("");
  const [isDragging, setIsDragging] = React.useState(false);
  const [errorMessage, setErrorMessage] = React.useState<string | null>(null);
  const [submitted, setSubmitted] = React.useState<ComplaintUploadResponse | null>(null);

  const uploadMutation = useMutation({
    mutationFn: (formData: FormData) => apiClient.uploadComplaint(formData),
  });

  function handleFileSelected(file: File | null) {
    setErrorMessage(null);
    setSelectedFile(file);
  }

  function handleDrop(event: React.DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files?.[0] ?? null;
    if (file) {
      handleFileSelected(file);
    }
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorMessage(null);

    if (!selectedFile) {
      setErrorMessage("Please select an audio recording file to upload.");
      return;
    }

    const formData = new FormData();
    formData.append("audio", selectedFile);
    if (customerName.trim()) {
      formData.append("customer_name", customerName.trim());
    }
    if (customerPhone.trim()) {
      formData.append("customer_phone", customerPhone.trim());
    }

    try {
      const result = await uploadMutation.mutateAsync(formData);
      setSubmitted(result);
      pushToast("Complaint recording uploaded.");
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.message
          : "Upload failed. Check the audio format and try again.";
      setErrorMessage(message);
      pushToast(message, "error");
    }
  }

  function handleReset() {
    setSelectedFile(null);
    setCustomerName("");
    setCustomerPhone("");
    setErrorMessage(null);
    setSubmitted(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  if (submitted) {
    return (
      <div className="space-y-4">
        <div className="flex items-start gap-3 rounded-md border border-neutral-200 bg-neutral-50 p-4 dark:border-neutral-800 dark:bg-neutral-900/50">
          <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
          <div className="space-y-1 text-sm">
            <p className="font-medium text-neutral-900 dark:text-neutral-100">
              Recording received
            </p>
            <p className="text-xs text-neutral-600 dark:text-neutral-400">
              Your complaint recording has been queued for transcription and review.
            </p>
          </div>
        </div>

        <dl className="divide-y divide-neutral-200 rounded-md border border-neutral-200 text-xs dark:divide-neutral-800 dark:border-neutral-800">
          <div className="flex items-center justify-between px-3 py-2">
            <dt className="text-neutral-500">Reference ID</dt>
            <dd className="font-mono text-neutral-900 dark:text-neutral-100">
              {submitted.id}
            </dd>
          </div>
          <div className="flex items-center justify-between px-3 py-2">
            <dt className="text-neutral-500">Processing state</dt>
            <dd className="capitalize text-neutral-900 dark:text-neutral-100">
              {submitted.processing_state}
            </dd>
          </div>
          <div className="flex items-center justify-between px-3 py-2">
            <dt className="text-neutral-500">Status</dt>
            <dd className="capitalize text-neutral-900 dark:text-neutral-100">
              {submitted.status}
            </dd>
          </div>
        </dl>

        <Button type="button" variant="secondary" className="w-full" onClick={handleReset}>
          Upload another recording
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div
        role="button"
        tabIndex={0}
        onClick={() => fileInputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            fileInputRef.current?.click();
          }
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-md border border-dashed px-4 py-8 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
          isDragging
            ? "border-accent bg-accent-subtle dark:bg-neutral-900"
            : "border-neutral-300 bg-neutral-50/60 hover:border-neutral-400 dark:border-neutral-700 dark:bg-neutral-900/40 dark:hover:border-neutral-600"
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept={ACCEPTED_AUDIO_EXTENSIONS}
          className="sr-only"
          aria-label="Audio recording file"
          onChange={(e) => handleFileSelected(e.target.files?.[0] ?? null)}
        />
        {selectedFile ? (
          <div className="flex items-center gap-2 text-sm text-neutral-900 dark:text-neutral-100">
            <FileAudio className="h-4 w-4 text-accent" />
            <span className="font-medium">{selectedFile.name}</span>
            <span className="text-xs text-neutral-500">
              ({(selectedFile.size / (1024 * 1024)).toFixed(2)} MB)
            </span>
          </div>
        ) : (
          <>
            <Upload className="mb-2 h-5 w-5 text-neutral-400" />
            <p className="text-sm font-medium text-neutral-800 dark:text-neutral-200">
              Select or drop an audio recording
            </p>
            <p className="mt-1 text-xs text-neutral-500 dark:text-neutral-400">
              WAV, MP3, M4A, OGG, WebM, or FLAC (English, Hindi, Marathi, Hinglish)
            </p>
          </>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label
            htmlFor="customer_name"
            className="mb-1.5 block text-xs font-medium text-neutral-700 dark:text-neutral-300"
          >
            Customer / Dealer name (optional)
          </label>
          <Input
            id="customer_name"
            name="customer_name"
            type="text"
            maxLength={120}
            placeholder="e.g. Suresh Patil"
            value={customerName}
            onChange={(e) => setCustomerName(e.target.value)}
          />
        </div>

        <div>
          <label
            htmlFor="customer_phone"
            className="mb-1.5 block text-xs font-medium text-neutral-700 dark:text-neutral-300"
          >
            Phone number (optional)
          </label>
          <Input
            id="customer_phone"
            name="customer_phone"
            type="tel"
            maxLength={32}
            placeholder="+91 98765 43210"
            value={customerPhone}
            onChange={(e) => setCustomerPhone(e.target.value)}
          />
        </div>
      </div>

      {errorMessage ? (
        <div
          role="alert"
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-400"
        >
          {errorMessage}
        </div>
      ) : null}

      <Button type="submit" className="w-full" disabled={uploadMutation.isPending}>
        {uploadMutation.isPending ? "Uploading..." : "Upload recording"}
      </Button>
    </form>
  );
}
