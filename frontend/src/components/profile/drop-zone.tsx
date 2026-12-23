"use client";

import { XIcon } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent } from "react";

import { Button } from "@/components/ui/button";

const MAX_PDF_BYTES = 5 * 1024 * 1024; // same as the API (MAX_PDF_BYTES)

type Props = {
  // Resolves to true if the file was read
  onFile: (file: File) => Promise<boolean>;
  disabled: boolean;
};

const hasFiles = (transfer: DataTransfer | null) =>
  transfer?.types.includes("Files") ?? false;

export function DropZone({ onFile, disabled }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [fileName, setFileName] = useState("");
  const [error, setError] = useState("");

  // A file dropped next to the zone must not be opened by the browser.
  // Dragged text is left alone, so it can still be dropped into a text field.
  useEffect(() => {
    function block(event: globalThis.DragEvent) {
      // Already handled by the zone
      if (event.defaultPrevented || !hasFiles(event.dataTransfer)) return;
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "none";
    }
    window.addEventListener("dragover", block);
    window.addEventListener("drop", block);
    return () => {
      window.removeEventListener("dragover", block);
      window.removeEventListener("drop", block);
    };
  }, []);

  async function select(file: File) {
    setFileName("");
    setError("");
    const isPdf =
      file.type === "application/pdf" ||
      file.name.toLowerCase().endsWith(".pdf");
    if (!isPdf) {
      setError(`"${file.name}" is not a PDF file.`);
    } else if (file.size > MAX_PDF_BYTES) {
      setError("The PDF is too large (max 5 MB).");
    } else if (await onFile(file)) {
      setFileName(file.name);
    }
  }

  function handleDragOver(event: DragEvent) {
    if (!hasFiles(event.dataTransfer)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = disabled ? "none" : "copy";
    setOver(!disabled);
  }

  function handleDrop(event: DragEvent) {
    if (!hasFiles(event.dataTransfer)) return;
    event.preventDefault();
    setOver(false);
    const file = event.dataTransfer.files[0];
    if (file && !disabled) select(file);
  }

  return (
    <div className="space-y-2">
      {/* A real button: focusable, and Enter or Space open the file dialog */}
      <button
        type="button"
        disabled={disabled}
        onClick={() => input.current?.click()}
        onDragOver={handleDragOver}
        onDragLeave={(e) => {
          // Moving onto a child of the zone is not leaving it
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
            setOver(false);
          }
        }}
        onDrop={handleDrop}
        className={`w-full rounded-xl border-2 border-dashed px-4 py-8 text-sm transition-colors outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 ${
          over ? "border-primary bg-primary/10" : "hover:border-primary"
        }`}
      >
        Drop your CV here (PDF) or click to browse
      </button>
      <input
        ref={input}
        type="file"
        accept="application/pdf"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          // Reset, so the same file can be chosen again
          e.target.value = "";
          if (file) select(file);
        }}
      />
      {fileName && (
        <p className="flex items-center gap-2 text-sm">
          <span className="min-w-0 truncate">{fileName}</span>
          <Button
            variant="ghost"
            size="icon-xs"
            aria-label={`Remove ${fileName}`}
            disabled={disabled}
            onClick={() => setFileName("")}
          >
            <XIcon />
          </Button>
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
