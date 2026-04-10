# StudyApp — Architecture Decision Record (ADR) v2

> Documento consolidado com todas as decisões de produto, arquitetura e design.
> Usar como Project Instructions no Claude.

---

## 1. Visão do Produto

### O que é
Web-app que transforma slides de aula (upload de .pptx, .pdf) em conteúdo de estudo interativo, visual e didático, gerado por IA.

### Filosofia central
- **Aesthetic & interactive first**: extremamente visual, bonito, gostoso de usar. O aluno "brinca" com o conteúdo.
- **Explicações realmente didáticas**: a IA não repete o slide — ela ensina, usando analogias, progressão de complexidade, e variedade visual.
- **Sem alucinação**: todo conteúdo gerado é grounded nos slides originais. Rastreabilidade por slide.
- **Inspiração**: "Explorable Explanations" (Bret Victor, Nicky Case) — aprender brincando, manipulando parâmetros, testando hipóteses.

### Nomenclatura
- **Folder**: pasta organizacional criada pelo usuário (ex: `2026/26.1/BD2`). Suporta subpastas (parent_id).
- **Study**: unidade de conteúdo gerada a partir de um upload de slides. Cada upload gera um Study dentro de uma Folder.

### Idioma
- Interface do app: inglês (default)
- Conteúdo gerado: idioma configurável pelo usuário (campo `language` no Study)

---

## 2. Stack Tecnológica

| Camada | Tecnologia | Justificativa |
|---|---|---|
| Frontend | React (Vite) + Tailwind + shadcn/ui | SPA estático, rápido de iterar, sem overhead de framework SSR |
| Routing | React Router v7 | Conteúdo privado, não precisa de SSR/SEO |
| Backend | FastAPI (Python) | Toda lógica num lugar só: parsing, LLM, validação, storage |
| Banco | PostgreSQL + JSONB | Relacional pra estrutura, JSONB pros blocos gerados |
| LLM | Gemini 2.5 Flash (multimodal) | Barato (~$0.02-0.05/study), rápido, visão, context window grande, JSON mode nativo |
| Parsing | python-pptx (.pptx) + pymupdf (.pdf) | Melhores libs pra extração de texto + imagens |
| Auth | Google OAuth (V1+, não na V0) | Público universitário |
| Deploy frontend | Vercel ou Netlify (SPA estático) | Grátis pra começar |
| Deploy backend | Railway / Fly.io / Hetzner | Flexibilidade pra FastAPI |
| Storage de arquivos | S3 ou Supabase Storage | Slides originais + imagens extraídas |

### Por que não Next.js?
- SSR/SSG irrelevante (conteúdo privado, sem SEO)
- API routes virariam proxy pro Python (que é necessário pro parsing)
- Centralizar toda lógica no FastAPI é mais simples e coeso
- Frontend React puro consome a API — sem camada intermediária

---

## 3. Design System

### Estética
Inspirada no tema **Baseline** do Obsidian: clean, minimalista, tipografia como protagonista. Sem cores desnecessárias. Restrito e intencional.

### Fontes
- **Display/Body**: Satoshi (via Fontshare)
- **Mono/Code/Data**: JetBrains Mono

### Paleta (Dark Mode)

```
Background:       #141414
Surface:          #1a1a1a
Surface hover:    #1e1e1e
Border:           rgba(255,255,255,0.055)
Border subtle:    rgba(255,255,255,0.035)

Text primary:     #e0e0e0
Text secondary:   #888888
Text muted:       #555555

Semantic colors (usados apenas em callouts e indicadores):
  Green:          #7aba8a  / rgba(122,186,138,0.06)
  Amber:          #c4a46c  / rgba(196,164,108,0.06)
  Red:            #c47070  / rgba(196,112,112,0.06)
  Cyan:           #7ab4ba  / rgba(122,180,186,0.06)
  Neutral:        #b8c4cc  / rgba(184,196,204,0.06)
```

**Regras**:
- Sem roxo/purple
- Cores semânticas só em callouts, badges, e indicadores de status
- Botão primário: text color (#e0e0e0) com background, inverte foreground/background
- Border-radius: 8px (inputs, cards pequenos), 10-12px (cards grandes, panels)
- Hover: sutil shift de background, nunca mudança de cor drástica

### Layout

**Sidebar** (200px fixa):
- Logo/nome do app no topo
- Navegação: Library, Settings
- Avatar + nome do usuário no fundo

**Content area** (centralizada, max-width 640-720px):
- Library: grid de cards com drill-down
- Study page: página longa com blocos em sequência

### Navegação da Library

**Card grid com drill-down** (estilo Finder/Apple Files):
- Folders renderizam como cards retangulares com nome + contagem de itens
- Studies renderizam como cards com título + summary + metadata (slides, idioma, data)
- Grid responsivo: `repeat(auto-fill, minmax(160px, 1fr))` pra folders, `minmax(220px, 1fr)` pra studies
- Breadcrumb no topo pra navegar pra qualquer nível anterior
- Clicar num folder card abre o próximo nível; clicar num study card abre o study

---

## 4. Abordagem de Geração de Conteúdo

### Decisão: JSON estruturado + componentes React pré-prontos

A LLM recebe o conteúdo extraído dos slides e retorna um JSON com blocos tipados. O frontend tem componentes visuais pré-programados pra cada tipo de bloco. A LLM decide a estrutura e o conteúdo; o frontend controla o design.

### Camada interativa
Bloco `interactive` com subtipos pré-definidos (slider_chart, toggle_comparison, input_output, step_simulator). A LLM preenche dados e parâmetros; o frontend renderiza o widget.

---

## 5. Schema dos Blocos de Conteúdo

### Estrutura top-level de um Study gerado

```json
{
  "title": "string",
  "summary": "string — 1-2 frases",
  "blocks": [ ...array ordenado de blocos ]
}
```

### Campos comuns a todo bloco

```json
{
  "id": "string — único (ex: blk_01)",
  "type": "string",
  "source_slides": [int] — NUNCA vazio,
  "order": int
}
```

### Tipos de bloco

#### `heading`
```json
{ "type": "heading", "level": 1 | 2 | 3, "text": "string" }
```

#### `text`
```json
{ "type": "text", "content": "string — markdown inline", "style": "default" | "lead" }
```
- `lead`: parágrafo de abertura, fonte maior. Prosa fluida, sem bullets.

#### `callout`
```json
{ "type": "callout", "variant": "info" | "warning" | "tip" | "example" | "definition", "title": "string | null", "content": "string" }
```
Cada variant tem cor semântica e ícone:
- definition → ◈ neutral
- example → ◇ amber  
- tip → → green
- warning → ! red
- info → i cyan

#### `key_points`
```json
{ "type": "key_points", "title": "string | null", "items": [{ "text": "string", "icon": "string | null" }] }
```
Máximo 7 itens. Único bloco que renderiza como lista.

#### `comparison`
```json
{ "type": "comparison", "title": "string | null", "layout": "table" | "cards",
  "columns": [{ "label": "string", "color": "string | null", "items": [{ "dimension": "string", "value": "string" }] }] }
```

#### `timeline`
```json
{ "type": "timeline", "title": "string | null", "orientation": "horizontal" | "vertical",
  "steps": [{ "label": "string", "description": "string", "icon": "string | null" }] }
```
Interatividade: step-through clicável.

#### `diagram`
```json
{ "type": "diagram", "title": "string | null", "diagram_type": "flowchart" | "tree" | "graph" | "er" | "cycle",
  "nodes": [{ "id": "string", "label": "string", "description": "string | null", "style": "default" | "highlight" | "muted" }],
  "edges": [{ "from": "string", "to": "string", "label": "string | null", "style": "solid" | "dashed" }] }
```
Interatividade: clicar nó expande description.

#### `formula`
```json
{ "type": "formula", "latex": "string", "description": "string | null",
  "variables": [{ "symbol": "string", "meaning": "string" }] | null }
```

#### `code`
```json
{ "type": "code", "language": "string", "code": "string", "title": "string | null", "explanation": "string | null" }
```

#### `image_ref`
```json
{ "type": "image_ref", "slide_number": int, "image_index": int, "alt_text": "string", "explanation": "string" }
```
NUNCA fabricar referências.

#### `interactive`
```json
{ "type": "interactive", "title": "string", "description": "string",
  "widget_type": "slider_chart" | "toggle_comparison" | "input_output" | "step_simulator", "config": { ... } }
```

**slider_chart config**: `parameters` (name, variable, min, max, step, default) + `outputs` (label, expression, chart_type)
**toggle_comparison config**: `option_a` + `option_b` (label, content)
**input_output config**: `input_label`, `input_type`, `options`, `cases` (input_match, output, explanation)
**step_simulator config**: `steps` (state, description, highlight)

#### `quiz` (V1+, já no schema)
```json
{ "type": "quiz", "question": "string", "quiz_type": "multiple_choice" | "true_false" | "fill_blank",
  "options": ["string"] | null, "correct_answer": "string", "explanation": "string" }
```

---

## 6. System Prompt da LLM

> O prompt completo está no arquivo `studyapp-system-prompt.md`. Pontos-chave:

- Instrução de idioma: `Generate ALL content in: {language}`
- Input: texto por slide + speaker notes + imagens (multimodal)
- Output: JSON único com title, summary, blocks
- `response_mime_type: "application/json"` (Gemini JSON mode nativo)
- Content Guidelines:
  1. Grounding obrigatório (source_slides nunca vazio)
  2. Ensinar, não repetir slides
  3. Variedade visual (máximo 2 text blocks seguidos)
  4. Progressive disclosure (definições antes do uso)
  5. Interativos com parcimônia (1-3 por study)
  6. Cobrir todos os slides
  7. Agrupar slides em seções temáticas

---

## 7. Pipeline de Processamento

### Comunicação: SSE (Server-Sent Events)

**Por quê**: comunicação unidirecional servidor→cliente. Padrão da indústria pra apps LLM. HTTP puro, auto-reconnect, sem timeout de 60s, sem infra extra (Redis/Celery) na V0.

### Fluxo

```
POST /studies          → salva arquivo, cria registro, retorna study_id
GET /studies/{id}/stream → abre SSE, processa tudo, manda eventos de progresso
GET /studies/{id}      → retorna study completo com blocos
```

### Etapas

**1. Upload**: valida arquivo (tipo, tamanho ≤50MB), salva no storage, cria registro com status `processing`.

**2. Parsing** (dentro do FastAPI):
- .pptx (python-pptx): texto por slide, imagens, speaker notes
- .pdf (pymupdf): texto por página, imagens
- Salva imagens no storage

**3. LLM Generation**:
- Monta prompt com texto + imagens multimodal
- Chama Gemini 2.5 Flash com JSON mode
- Validação: parseia JSON, verifica source_slides, verifica image_refs, remove blocos inválidos

**4. Storage**: salva blocos como JSONB no Postgres, status → `ready`

**5. Render**: frontend itera sobre blocks, renderiza com componentes React correspondentes

### Eventos SSE

```
event: progress → {"step": "parsing", "progress": 40, "message": "Extracting images..."}
event: progress → {"step": "generating", "progress": 70, "message": "Building interactive blocks..."}
event: complete → {"study_id": "..."}
event: error   → {"message": "Failed to process slides"}
```

### Custo estimado
~$0.02-0.05 por study (30 slides com imagens) no Gemini 2.5 Flash.

---

## 8. Modelo de Dados (PostgreSQL)

### V0 (sem auth)

```sql
CREATE TABLE folders (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  parent_id UUID REFERENCES folders(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE studies (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  folder_id UUID REFERENCES folders(id) ON DELETE SET NULL,
  title TEXT,
  summary TEXT,
  status TEXT NOT NULL DEFAULT 'processing', -- processing | ready | failed
  language TEXT NOT NULL DEFAULT 'en',
  source_filename TEXT NOT NULL,
  source_file_url TEXT NOT NULL,
  total_slides INTEGER,
  blocks JSONB,
  generated_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);
```

### V1 (com auth, adiciona)

```sql
-- user_id em folders e studies
-- tabela usage pra controle freemium
CREATE TABLE usage (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES users(id) ON DELETE CASCADE,
  month TEXT NOT NULL, -- '2026-04'
  studies_created INTEGER DEFAULT 0,
  UNIQUE(user_id, month)
);
```

---

## 9. Anti-Alucinação

1. **Grounding obrigatório**: todo bloco tem `source_slides`. Prompt instrui: "só use informação dos slides."
2. **UI de verificação**: badge "s.4" aparece no hover de cada bloco. Clica → mostra slide original ao lado.
3. **V1+**: segundo pass de verificação com LLM checando fidelidade.

---

## 10. Roadmap

### V0 — Protótipo interno (sem auth, só pra testar)
- [ ] Setup: Vite + React + Tailwind + shadcn/ui
- [ ] Setup: FastAPI + PostgreSQL
- [ ] Componentes React pra todos os blocos (seguindo o design system definido)
- [ ] Sidebar + Library com card grid drill-down
- [ ] Página do Study renderizando blocos
- [ ] Upload de .pptx e .pdf
- [ ] Parsing com python-pptx e pymupdf (texto + imagens + speaker notes)
- [ ] Geração via Gemini 2.5 Flash (multimodal, JSON mode)
- [ ] Validação do JSON gerado
- [ ] SSE pra progresso de geração
- [ ] Tela de upload com progresso
- [ ] Settings (idioma default, show source slides)
- [ ] Storage local ou S3 básico pra arquivos

### V1 — MVP público
- [ ] Auth com Google OAuth
- [ ] Controle de uso (freemium: 5 studies/mês free, Pro com limite alto)
- [ ] Regeneração de Study
- [ ] Persistência de preferências do usuário
- [ ] Deploy: frontend Vercel + backend Railway/Fly.io
- [ ] Onboarding básico

### V2 — Expansão
- [ ] Quizzes e exercícios interativos
- [ ] Glossário automático (baseado nos callouts de `definition`)
- [ ] Annotations inline em blocos de código
- [ ] Segundo pass de verificação anti-alucinação
- [ ] Sistema de pagamento
- [ ] Normalização de blocos em tabela separada

### V3 — Avançado
- [ ] Código React gerado pela LLM pra interativos avançados (com sandbox)
- [ ] Busca semântica entre Studies
- [ ] Compartilhamento de Studies entre alunos
- [ ] Spaced repetition com quizzes
- [ ] Light mode
