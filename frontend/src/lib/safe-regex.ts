// LLM outputs are treated as data, not code.
// The InputOutput interactive widget matches user input against patterns
// supplied by the model. This module wraps RegExp with a length cap and a
// structural check that rejects the classic ReDoS shapes — nested
// quantifiers like (.+)+ or (a|a)* — before they ever reach the engine.

const MAX_PATTERN_LENGTH = 200
const MAX_INPUT_LENGTH = 500

const NESTED_QUANTIFIER = /\([^()]*[+*?|][^()]*\)\s*[+*]/

export function isSafePattern(pattern: string): boolean {
  if (pattern.length === 0 || pattern.length > MAX_PATTERN_LENGTH) return false
  if (NESTED_QUANTIFIER.test(pattern)) return false
  return true
}

export function safeRegexTest(pattern: string, input: string): boolean {
  if (input.length > MAX_INPUT_LENGTH) return false
  if (!isSafePattern(pattern)) {
    return pattern.toLowerCase() === input.toLowerCase()
  }
  try {
    return new RegExp(`^${pattern}$`, "i").test(input)
  } catch {
    return pattern.toLowerCase() === input.toLowerCase()
  }
}
