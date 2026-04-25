import { useCallback, useRef, useState } from "react"
import { useLocation, useNavigate, useSearchParams } from "react-router"
import { FileUp } from "lucide-react"

import { Button } from "@/components/ui/button"
import { BASE_URL } from "@/lib/api"
import { cn } from "@/lib/utils"
import type { BreadcrumbSegment } from "@/features/library/LibraryBreadcrumb"

const ACCEPTED = ".pptx,.pdf"
const MAX_SIZE_MB = 50
const LANGUAGES = [
  { value: "en", label: "English" },
  { value: "pt", label: "Portuguese" },
  { value: "es", label: "Spanish" },
]

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export default function UploadPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams] = useSearchParams()
  const folderId = searchParams.get("folder_id")
  const folderPath = (
    location.state as { folderPath?: BreadcrumbSegment[] } | null
  )?.folderPath

  const inputRef = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [language, setLanguage] = useState("en")
  const [isDragging, setIsDragging] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleFile = useCallback((f: File) => {
    setError(null)
    const ext = f.name.split(".").pop()?.toLowerCase()
    if (ext !== "pptx" && ext !== "pdf") {
      setError("Only .pptx and .pdf files are supported")
      return
    }
    if (f.size > MAX_SIZE_MB * 1024 * 1024) {
      setError(`File too large. Maximum size is ${MAX_SIZE_MB}MB`)
      return
    }
    setFile(f)
  }, [])

  function handleDrop(e: React.DragEvent) {
    e.preventDefault()
    setIsDragging(false)
    const dropped = e.dataTransfer.files[0]
    if (dropped) handleFile(dropped)
  }

  function handleInputChange(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = e.target.files?.[0]
    if (selected) handleFile(selected)
  }

  async function handleSubmit() {
    if (!file) return

    setIsUploading(true)
    setError(null)

    try {
      const params = new URLSearchParams({ language })
      if (folderId) params.set("folder_id", folderId)

      const formData = new FormData()
      formData.append("file", file)

      const res = await fetch(`${BASE_URL}/studies?${params}`, {
        method: "POST",
        body: formData,
      })

      if (!res.ok) {
        const body = await res.json().catch(() => null)
        throw new Error(body?.detail ?? `Upload failed (${res.status})`)
      }

      const data = (await res.json()) as { study_id: string }
      navigate(`/study/${data.study_id}`, {
        replace: true,
        state: { folderPath },
      })
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed")
      setIsUploading(false)
    }
  }

  function handleCancel() {
    if (folderPath) {
      navigate("/library", { state: { folderPath } })
      return
    }
    navigate(-1)
  }

  return (
    <div className="mx-auto w-full max-w-[720px] px-8 py-10">
      <h1 className="mb-1 text-2xl font-bold tracking-tight text-foreground">
        New study
      </h1>
      <p className="mb-8 text-[13px] text-text-muted">
        Upload lecture slides to generate interactive study content
      </p>

      {/* Drop zone */}
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault()
          setIsDragging(true)
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={cn(
          "mb-6 flex w-full flex-col items-center gap-3 rounded-xl border-2 border-dashed px-6 py-12 transition-colors",
          isDragging
            ? "border-nebula-primary bg-nebula-primary/5"
            : "border-border hover:border-text-muted",
          file && "border-solid border-nebula-primary/40 bg-nebula-primary/5",
        )}
      >
        <FileUp className="size-8 text-text-muted" />
        {file ? (
          <div className="text-center">
            <p className="text-sm font-medium text-foreground">{file.name}</p>
            <p className="mt-0.5 text-xs text-text-muted">
              {formatFileSize(file.size)}
            </p>
          </div>
        ) : (
          <div className="text-center">
            <p className="text-sm text-text-secondary">
              Drop your file here or click to browse
            </p>
            <p className="mt-0.5 text-xs text-text-muted">
              .pptx or .pdf, up to {MAX_SIZE_MB}MB
            </p>
          </div>
        )}
      </button>

      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED}
        onChange={handleInputChange}
        className="hidden"
      />

      {/* Language */}
      <div className="mb-8">
        <label className="mb-2 block text-[13px] font-medium text-foreground">
          Content language
        </label>
        <div className="flex gap-1.5">
          {LANGUAGES.map((lang) => (
            <button
              key={lang.value}
              onClick={() => setLanguage(lang.value)}
              className={cn(
                "rounded-lg px-3 py-1.5 text-sm transition-colors",
                language === lang.value
                  ? "bg-primary text-primary-foreground"
                  : "bg-surface text-text-secondary hover:bg-muted",
              )}
            >
              {lang.label}
            </button>
          ))}
        </div>
      </div>

      {/* Error */}
      {error && (
        <p className="mb-4 text-sm text-nebula-rose">{error}</p>
      )}

      {/* Actions */}
      <div className="flex gap-2">
        <Button
          onClick={handleSubmit}
          disabled={!file || isUploading}
        >
          {isUploading ? "Uploading..." : "Generate study"}
        </Button>
        <Button variant="outline" onClick={handleCancel}>
          Cancel
        </Button>
      </div>
    </div>
  )
}
