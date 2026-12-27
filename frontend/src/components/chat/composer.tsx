"use client";

import { useId, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { chatApi, type JobAdFile } from "@/lib/chat-api";

const MAX_CHARS = 10000; // checked by the API (config.MAX_AD_CHARS)

type Props = {
  busy: boolean;
  onSend: (message: string, jobAd: JobAdFile | null) => Promise<boolean>;
};

// Question plus an optional job ad file. The input is kept if sending fails.
export function Composer({ busy, onSend }: Props) {
  const id = useId();
  const fileInput = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [reading, setReading] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || reading || (!message.trim() && !file)) return;
    setError("");
    let jobAd: JobAdFile | null = null;
    if (file) {
      setReading(true);
      try {
        const pdf = file.name.toLowerCase().endsWith(".pdf");
        const text = pdf ? (await chatApi.readPdf(file)).text : await file.text();
        jobAd = { file_name: file.name.slice(-200), text };
      } catch (e) {
        setError(e instanceof Error ? e.message : "Could not read the file.");
        return;
      } finally {
        setReading(false);
      }
    }
    if (await onSend(message, jobAd)) {
      setMessage("");
      setFile(null);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <Label htmlFor={id}>Ask about your career change, or paste / attach a job ad</Label>
      <textarea
        id={id}
        rows={3}
        value={message}
        disabled={busy}
        onChange={(e) => setMessage(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) submit(e);
        }}
        className="w-full rounded-lg border border-input bg-transparent px-2.5 py-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50"
      />
      <p className={`text-xs ${message.length > MAX_CHARS ? "text-destructive" : "text-muted-foreground"}`}>
        {message.length} / {MAX_CHARS} characters
      </p>
      <input
        ref={fileInput}
        type="file"
        accept=".pdf,.txt"
        aria-label="Job ad file (PDF or TXT)"
        disabled={busy || reading}
        onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        className="block w-full text-sm text-muted-foreground"
      />
      <Button type="submit" size="lg" disabled={busy || reading || message.length > MAX_CHARS}>
        {reading ? "Reading file…" : busy ? "Please wait…" : "Send"}
      </Button>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </form>
  );
}
