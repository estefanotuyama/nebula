export interface StudyLanguageOption {
  value: string
  label: string
}

export const STUDY_LANGUAGES: readonly StudyLanguageOption[] = [
  { value: "en", label: "English" },
  { value: "pt", label: "Portuguese" },
  { value: "es", label: "Spanish" },
] as const

export const DEFAULT_STUDY_LANGUAGE = "en"
