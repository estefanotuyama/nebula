// LLM outputs are treated as data, not code.
// This module evaluates a tightly-restricted math expression grammar against
// a caller-supplied numeric scope. It exists to replace `new Function(...)`,
// which would execute arbitrary JavaScript from model output.
//
// Grammar (recursive-descent, ^ is right-associative exponent):
//   expr   := term (('+' | '-') term)*
//   term   := power (('*' | '/') power)*
//   power  := unary ('^' power)?
//   unary  := ('+' | '-') unary | call
//   call   := IDENT '(' expr (',' expr)* ')' | atom
//   atom   := NUMBER | IDENT | '(' expr ')'

export class SafeExprError extends Error {
  constructor(message: string) {
    super(message)
    this.name = "SafeExprError"
  }
}

const ALLOWED_FUNCTIONS: Record<string, (...args: number[]) => number> = {
  log: Math.log,
  ln: Math.log,
  log2: Math.log2,
  log10: Math.log10,
  sqrt: Math.sqrt,
  min: Math.min,
  max: Math.max,
  abs: Math.abs,
  floor: Math.floor,
  ceil: Math.ceil,
  round: Math.round,
}

type Token =
  | { kind: "num"; value: number; pos: number }
  | { kind: "ident"; value: string; pos: number }
  | { kind: "op"; value: "+" | "-" | "*" | "/" | "^"; pos: number }
  | { kind: "lparen"; pos: number }
  | { kind: "rparen"; pos: number }
  | { kind: "comma"; pos: number }
  | { kind: "eof"; pos: number }

const MAX_EXPR_LENGTH = 200

function tokenize(input: string): Token[] {
  if (input.length > MAX_EXPR_LENGTH) {
    throw new SafeExprError(
      `expression too long (${input.length} > ${MAX_EXPR_LENGTH})`,
    )
  }

  const tokens: Token[] = []
  let i = 0

  while (i < input.length) {
    const c = input[i]

    if (c === " " || c === "\t") {
      i++
      continue
    }

    if (c >= "0" && c <= "9") {
      const start = i
      while (i < input.length && input[i] >= "0" && input[i] <= "9") i++
      if (input[i] === ".") {
        i++
        while (i < input.length && input[i] >= "0" && input[i] <= "9") i++
      }
      const raw = input.slice(start, i)
      const n = Number(raw)
      if (!Number.isFinite(n)) {
        throw new SafeExprError(`invalid number at position ${start}: ${raw}`)
      }
      tokens.push({ kind: "num", value: n, pos: start })
      continue
    }

    if ((c >= "a" && c <= "z") || (c >= "A" && c <= "Z") || c === "_") {
      const start = i
      while (
        i < input.length &&
        ((input[i] >= "a" && input[i] <= "z") ||
          (input[i] >= "A" && input[i] <= "Z") ||
          (input[i] >= "0" && input[i] <= "9") ||
          input[i] === "_")
      ) {
        i++
      }
      tokens.push({ kind: "ident", value: input.slice(start, i), pos: start })
      continue
    }

    if (c === "+" || c === "-" || c === "*" || c === "/" || c === "^") {
      tokens.push({ kind: "op", value: c, pos: i })
      i++
      continue
    }

    if (c === "(") {
      tokens.push({ kind: "lparen", pos: i })
      i++
      continue
    }

    if (c === ")") {
      tokens.push({ kind: "rparen", pos: i })
      i++
      continue
    }

    if (c === ",") {
      tokens.push({ kind: "comma", pos: i })
      i++
      continue
    }

    throw new SafeExprError(
      `unexpected character ${JSON.stringify(c)} at position ${i}`,
    )
  }

  tokens.push({ kind: "eof", pos: input.length })
  return tokens
}

class Parser {
  private pos = 0

  constructor(
    private tokens: Token[],
    private scope: Record<string, number>,
  ) {}

  private peek(): Token {
    return this.tokens[this.pos]
  }

  private consume(): Token {
    return this.tokens[this.pos++]
  }

  parse(): number {
    const value = this.expr()
    const last = this.peek()
    if (last.kind !== "eof") {
      throw new SafeExprError(
        `unexpected token at position ${last.pos}: ${describe(last)}`,
      )
    }
    return value
  }

  private expr(): number {
    let left = this.term()
    while (true) {
      const t = this.peek()
      if (t.kind === "op" && (t.value === "+" || t.value === "-")) {
        this.consume()
        const right = this.term()
        left = t.value === "+" ? left + right : left - right
      } else {
        return left
      }
    }
  }

  private term(): number {
    let left = this.power()
    while (true) {
      const t = this.peek()
      if (t.kind === "op" && (t.value === "*" || t.value === "/")) {
        this.consume()
        const right = this.power()
        left = t.value === "*" ? left * right : left / right
      } else {
        return left
      }
    }
  }

  private power(): number {
    const base = this.unary()
    const t = this.peek()
    if (t.kind === "op" && t.value === "^") {
      this.consume()
      const exp = this.power()
      return Math.pow(base, exp)
    }
    return base
  }

  private unary(): number {
    const t = this.peek()
    if (t.kind === "op" && (t.value === "+" || t.value === "-")) {
      this.consume()
      const inner = this.unary()
      return t.value === "-" ? -inner : inner
    }
    return this.call()
  }

  private call(): number {
    const t = this.peek()
    if (t.kind === "ident" && this.tokens[this.pos + 1]?.kind === "lparen") {
      this.consume()
      this.consume()
      const fn = ALLOWED_FUNCTIONS[t.value]
      if (!fn) {
        throw new SafeExprError(
          `unknown function "${t.value}" at position ${t.pos}`,
        )
      }
      const args: number[] = []
      if (this.peek().kind !== "rparen") {
        args.push(this.expr())
        while (this.peek().kind === "comma") {
          this.consume()
          args.push(this.expr())
        }
      }
      const close = this.consume()
      if (close.kind !== "rparen") {
        throw new SafeExprError(
          `expected ')' at position ${close.pos}, got ${describe(close)}`,
        )
      }
      return fn(...args)
    }
    return this.atom()
  }

  private atom(): number {
    const t = this.consume()
    if (t.kind === "num") return t.value
    if (t.kind === "ident") {
      if (!Object.prototype.hasOwnProperty.call(this.scope, t.value)) {
        throw new SafeExprError(
          `unknown variable "${t.value}" at position ${t.pos}`,
        )
      }
      const v = this.scope[t.value]
      if (typeof v !== "number" || !Number.isFinite(v)) {
        throw new SafeExprError(
          `variable "${t.value}" is not a finite number`,
        )
      }
      return v
    }
    if (t.kind === "lparen") {
      const value = this.expr()
      const close = this.consume()
      if (close.kind !== "rparen") {
        throw new SafeExprError(
          `expected ')' at position ${close.pos}, got ${describe(close)}`,
        )
      }
      return value
    }
    throw new SafeExprError(
      `unexpected token at position ${t.pos}: ${describe(t)}`,
    )
  }
}

function describe(t: Token): string {
  switch (t.kind) {
    case "num":
      return `number ${t.value}`
    case "ident":
      return `identifier "${t.value}"`
    case "op":
      return `operator "${t.value}"`
    case "lparen":
      return `"("`
    case "rparen":
      return `")"`
    case "comma":
      return `","`
    case "eof":
      return "end of input"
  }
}

export function safeEvaluate(
  expression: string,
  scope: Record<string, number>,
): number {
  const tokens = tokenize(expression)
  const parser = new Parser(tokens, scope)
  const result = parser.parse()
  if (!Number.isFinite(result)) {
    throw new SafeExprError("expression did not evaluate to a finite number")
  }
  return result
}
