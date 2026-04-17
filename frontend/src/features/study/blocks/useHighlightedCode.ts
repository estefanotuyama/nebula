import { useState, useEffect } from "react"
import { codeToHtml } from "shiki"

const languageMap: Record<string, string> = {
  js: "javascript",
  ts: "typescript",
  py: "python",
  rb: "ruby",
  sh: "bash",
  yml: "yaml",
  md: "markdown",
}

function mapLanguage(lang: string): string {
  return languageMap[lang.toLowerCase()] ?? lang.toLowerCase()
}

export function useHighlightedCode(code: string, language: string): string | null {
  const [html, setHtml] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false

    codeToHtml(code, {
      lang: mapLanguage(language),
      theme: "github-dark-default",
    })
      .then((result) => {
        if (!cancelled) setHtml(result)
      })
      .catch(() => {
        if (!cancelled) setHtml(null)
      })

    return () => {
      cancelled = true
    }
  }, [code, language])

  return html
}
