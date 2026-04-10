import { useState, useEffect } from "react";

const mockStudy = {
  title: "Database Normalization",
  summary: "A comprehensive guide to the three normal forms, their purpose, and how to apply them to eliminate data redundancy.",
  folder: "2026 / 26.1 / BD2",
  totalSlides: 30,
  language: "EN",
  blocks: [
    { id: "blk_01", type: "heading", order: 1, source_slides: [1], level: 1, text: "Database Normalization" },
    { id: "blk_02", type: "text", order: 2, source_slides: [1, 2], style: "lead", content: "Normalization is the process of organizing data in a relational database to **reduce redundancy** and **improve data integrity**. Think of it as cleaning up a messy spreadsheet — you're splitting tangled data into well-structured, related tables." },
    { id: "blk_03", type: "callout", order: 3, source_slides: [2], variant: "definition", title: "Normalization", content: "A systematic approach to decomposing tables to eliminate data redundancy and undesirable characteristics like insertion, update, and deletion anomalies." },
    { id: "blk_04", type: "heading", order: 4, source_slides: [3], level: 2, text: "Why Normalize?" },
    { id: "blk_05", type: "text", order: 5, source_slides: [3], style: "default", content: "Imagine a table where every order row repeats the customer's full address. When that customer moves, you'd need to update **every single row** — miss one and your data is inconsistent. That's an *update anomaly*, and it's exactly what normalization prevents." },
    { id: "blk_06", type: "comparison", order: 6, source_slides: [3, 4], title: "Before vs After Normalization", layout: "cards", columns: [
      { label: "Denormalized", color: "muted", items: [
        { dimension: "Redundancy", value: "Customer data repeated in every order row" },
        { dimension: "Updates", value: "Must update multiple rows for one change" },
        { dimension: "Deletion risk", value: "Deleting last order loses customer data" }
      ]},
      { label: "Normalized", color: "accent", items: [
        { dimension: "Redundancy", value: "Customer stored once, referenced by ID" },
        { dimension: "Updates", value: "Single row update propagates everywhere" },
        { dimension: "Deletion risk", value: "Customer exists independently of orders" }
      ]}
    ]},
    { id: "blk_07", type: "heading", order: 7, source_slides: [5], level: 2, text: "The Three Normal Forms" },
    { id: "blk_08", type: "timeline", order: 8, source_slides: [5, 6, 7, 8], title: null, orientation: "horizontal", steps: [
      { label: "1NF", description: "Eliminate repeating groups. Every cell holds a single, atomic value.", icon: null },
      { label: "2NF", description: "Remove partial dependencies. Every non-key column depends on the whole primary key.", icon: null },
      { label: "3NF", description: "Remove transitive dependencies. Non-key columns depend only on the primary key, nothing else.", icon: null }
    ]},
    { id: "blk_09", type: "heading", order: 9, source_slides: [6], level: 3, text: "First Normal Form (1NF)" },
    { id: "blk_10", type: "text", order: 10, source_slides: [6], style: "default", content: "A table is in 1NF when every column contains only **atomic values** — no lists, no comma-separated strings, no nested structures. Each row must be uniquely identifiable." },
    { id: "blk_11", type: "callout", order: 11, source_slides: [6], variant: "example", title: "1NF Violation", content: "A column `phone_numbers` containing `'555-1234, 555-5678'` violates 1NF. Split it into separate rows or a related table." },
    { id: "blk_12", type: "code", order: 12, source_slides: [6], language: "sql", title: "Fixing a 1NF violation", code: "-- Before: violates 1NF\nCREATE TABLE students (\n  id INT PRIMARY KEY,\n  name VARCHAR(100),\n  phones VARCHAR(255)  -- '555-1234, 555-5678'\n);\n\n-- After: 1NF compliant\nCREATE TABLE students (\n  id INT PRIMARY KEY,\n  name VARCHAR(100)\n);\n\nCREATE TABLE student_phones (\n  student_id INT REFERENCES students(id),\n  phone VARCHAR(20),\n  PRIMARY KEY (student_id, phone)\n);", explanation: "We moved the multi-valued phone column into its own table, where each phone number gets its own row." },
    { id: "blk_13", type: "diagram", order: 13, source_slides: [7, 8], title: "Dependencies in 2NF", diagram_type: "graph", nodes: [
      { id: "pk", label: "Primary Key", description: "Composite key (student_id, course_id) identifying enrollment", style: "highlight" },
      { id: "grade", label: "grade", description: "Depends on both student and course — full dependency ✓", style: "default" },
      { id: "student_name", label: "student_name", description: "Depends only on student_id — partial dependency ✗", style: "muted" },
      { id: "course_name", label: "course_name", description: "Depends only on course_id — partial dependency ✗", style: "muted" }
    ], edges: [
      { from: "pk", to: "grade", label: "full", style: "solid" },
      { from: "pk", to: "student_name", label: "partial", style: "dashed" },
      { from: "pk", to: "course_name", label: "partial", style: "dashed" }
    ]},
    { id: "blk_14", type: "callout", order: 14, source_slides: [8], variant: "warning", title: "Common Mistake", content: "Students often confuse 2NF with 3NF. Remember: **2NF** is about the primary key (partial dependencies), **3NF** is about non-key columns depending on other non-key columns (transitive dependencies)." },
    { id: "blk_15", type: "interactive", order: 15, source_slides: [5, 6, 7, 8], title: "Explore: How redundancy grows", description: "Adjust the number of orders per customer to see how many duplicate rows a denormalized table creates.", widget_type: "slider_chart", config: {
      parameters: [
        { name: "Customers", variable: "c", min: 10, max: 500, step: 10, default: 100 },
        { name: "Avg orders per customer", variable: "o", min: 1, max: 20, step: 1, default: 5 }
      ],
      outputs: [
        { label: "Denormalized rows", expression: "c * o", chart_type: null },
        { label: "Normalized rows", expression: "c + (c * o)", chart_type: null },
        { label: "Wasted fields", expression: "(c * o) - c", chart_type: null }
      ]
    }},
    { id: "blk_16", type: "callout", order: 16, source_slides: [9], variant: "tip", title: "Study tip", content: "To check if a table is in 3NF, ask: *\"Does every non-key column tell me something about the key, the whole key, and nothing but the key?\"* If yes, you're in 3NF." },
    { id: "blk_17", type: "key_points", order: 17, source_slides: [1, 5, 6, 7, 8, 9], title: "Key Takeaways", items: [
      { text: "Normalization eliminates redundancy and prevents anomalies", icon: "→" },
      { text: "1NF: atomic values only — no lists in cells", icon: "→" },
      { text: "2NF: no partial dependencies on composite keys", icon: "→" },
      { text: "3NF: no transitive dependencies between non-key columns", icon: "→" },
      { text: "Each form builds on the previous — you can't skip ahead", icon: "→" }
    ]},
    { id: "blk_18", type: "formula", order: 18, source_slides: [8], latex: "R ∈ 3NF ⟺ ∀ X → A : X is superkey ∨ A is prime", description: "A relation R is in Third Normal Form if, for every functional dependency X → A, either X is a superkey or A is a prime attribute.", variables: [
      { symbol: "R", meaning: "A relation (table)" },
      { symbol: "X", meaning: "Determinant attributes" },
      { symbol: "A", meaning: "Dependent attribute" }
    ]}
  ]
};

const c = {
  bg: "#141414", surface: "#1a1a1a", border: "rgba(255,255,255,0.055)", borderSubtle: "rgba(255,255,255,0.035)",
  text: "#e0e0e0", textSec: "#888", textMut: "#555",
  green: "#7aba8a", greenBg: "rgba(122,186,138,0.06)",
  amber: "#c4a46c", amberBg: "rgba(196,164,108,0.06)",
  red: "#c47070", redBg: "rgba(196,112,112,0.06)",
  cyan: "#7ab4ba", cyanBg: "rgba(122,180,186,0.06)",
  neutral: "#b8c4cc", neutralBg: "rgba(184,196,204,0.06)",
};

const calloutMap = {
  definition: { icon: "◈", color: c.neutral, bg: c.neutralBg },
  example: { icon: "◇", color: c.amber, bg: c.amberBg },
  tip: { icon: "→", color: c.green, bg: c.greenBg },
  warning: { icon: "!", color: c.red, bg: c.redBg },
  info: { icon: "i", color: c.cyan, bg: c.cyanBg },
};

function Md({ children: t }) {
  return <>{t.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g).map((p, i) => {
    if (p.startsWith("**")) return <strong key={i} style={{ color: c.text, fontWeight: 550 }}>{p.slice(2,-2)}</strong>;
    if (p.startsWith("*") && p.endsWith("*")) return <em key={i}>{p.slice(1,-1)}</em>;
    if (p.startsWith("`")) return <code key={i} style={{ background: "rgba(255,255,255,0.045)", padding: "1px 5px", borderRadius: 3, fontSize: "0.88em", fontFamily: "var(--m)" }}>{p.slice(1,-1)}</code>;
    return <span key={i}>{p}</span>;
  })}</>;
}

function Src({ s }) {
  return <div className="src" style={{ display: "flex", gap: 4, marginTop: 10, opacity: 0, transition: "opacity 0.2s" }}>
    {s.map(n => <span key={n} style={{ fontSize: 10, color: c.textMut, fontFamily: "var(--m)", letterSpacing: "0.02em" }}>s.{n}</span>)}
  </div>;
}

function HeadingBlock({ block: b }) {
  const s = { 1: [28, 700, 52, "-0.03em", c.text], 2: [20, 600, 44, "-0.02em", c.text], 3: [16, 600, 32, "-0.01em", c.textSec] }[b.level];
  return <div style={{ marginTop: s[2], marginBottom: 4 }}><h2 style={{ fontSize: s[0], fontWeight: s[1], letterSpacing: s[3], color: s[4], margin: 0, lineHeight: 1.25 }}>{b.text}</h2></div>;
}

function TextBlock({ block: b }) {
  const l = b.style === "lead";
  return <div className="bh" style={{ marginBottom: 2 }}><p style={{ fontSize: l ? 16.5 : 15, lineHeight: 1.8, color: l ? c.textSec : "#777", margin: 0 }}><Md>{b.content}</Md></p><Src s={b.source_slides} /></div>;
}

function CalloutBlock({ block: b }) {
  const s = calloutMap[b.variant];
  return <div className="bh" style={{ margin: "18px 0", padding: "14px 18px", background: s.bg, borderRadius: 8, borderLeft: `2px solid ${s.color}` }}>
    <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: b.title ? 6 : 0 }}>
      <span style={{ fontSize: 12, color: s.color, fontFamily: "var(--m)", fontWeight: 600 }}>{s.icon}</span>
      {b.title && <span style={{ fontSize: 11.5, fontWeight: 600, color: s.color, letterSpacing: "0.04em", textTransform: "uppercase" }}>{b.title}</span>}
    </div>
    <p style={{ fontSize: 14, lineHeight: 1.75, color: c.textSec, margin: 0 }}><Md>{b.content}</Md></p>
    <Src s={b.source_slides} />
  </div>;
}

function KeyPointsBlock({ block: b }) {
  return <div className="bh" style={{ margin: "22px 0", padding: "18px 22px", background: c.surface, borderRadius: 8, border: `1px solid ${c.border}` }}>
    {b.title && <p style={{ fontSize: 11, fontWeight: 600, color: c.textMut, textTransform: "uppercase", letterSpacing: "0.06em", margin: "0 0 12px 0" }}>{b.title}</p>}
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {b.items.map((it, i) => <div key={i} style={{ display: "flex", gap: 10, alignItems: "baseline" }}>
        <span style={{ fontSize: 12, color: c.textMut, fontFamily: "var(--m)", flexShrink: 0 }}>{it.icon || "·"}</span>
        <span style={{ fontSize: 14, color: c.textSec, lineHeight: 1.6 }}>{it.text}</span>
      </div>)}
    </div>
    <Src s={b.source_slides} />
  </div>;
}

function ComparisonBlock({ block: b }) {
  return <div className="bh" style={{ margin: "22px 0" }}>
    {b.title && <p style={{ fontSize: 14, fontWeight: 550, color: c.text, margin: "0 0 12px 0" }}>{b.title}</p>}
    <div style={{ display: "grid", gridTemplateColumns: `repeat(${b.columns.length}, 1fr)`, gap: 10 }}>
      {b.columns.map((col, ci) => <div key={ci} style={{ background: c.surface, border: `1px solid ${c.border}`, borderRadius: 8, padding: "16px 18px" }}>
        <p style={{ fontSize: 12, fontWeight: 600, color: col.color === "accent" ? c.green : c.textMut, textTransform: "uppercase", letterSpacing: "0.05em", margin: "0 0 14px 0" }}>{col.label}</p>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {col.items.map((it, ii) => <div key={ii}>
            <p style={{ fontSize: 10.5, fontWeight: 600, color: c.textMut, textTransform: "uppercase", letterSpacing: "0.04em", margin: "0 0 2px 0" }}>{it.dimension}</p>
            <p style={{ fontSize: 13.5, color: c.textSec, lineHeight: 1.55, margin: 0 }}>{it.value}</p>
          </div>)}
        </div>
      </div>)}
    </div>
    <Src s={b.source_slides} />
  </div>;
}

function TimelineBlock({ block: b }) {
  const [a, setA] = useState(0);
  return <div className="bh" style={{ margin: "26px 0" }}>
    <div style={{ display: "flex", alignItems: "center", marginBottom: 20 }}>
      {b.steps.map((s, i) => <div key={i} style={{ display: "flex", alignItems: "center", flex: 1 }}>
        <div onClick={() => setA(i)} style={{
          width: 36, height: 36, borderRadius: "50%", display: "flex", alignItems: "center", justifyContent: "center",
          background: i === a ? c.text : "transparent", border: i === a ? "none" : `1px solid ${c.border}`,
          color: i === a ? c.bg : c.textMut, fontSize: 12, fontWeight: 600, cursor: "pointer", transition: "all 0.25s",
          zIndex: 2, flexShrink: 0, fontFamily: "var(--m)",
        }}>{i + 1}</div>
        {i < b.steps.length - 1 && <div style={{ flex: 1, height: 1, background: i < a ? c.textMut : c.border, transition: "background 0.25s" }} />}
      </div>)}
    </div>
    <div style={{ textAlign: "center", maxWidth: 440, margin: "0 auto" }}>
      <p style={{ fontSize: 15, fontWeight: 600, color: c.text, margin: "0 0 4px" }}>{b.steps[a].label}</p>
      <p style={{ fontSize: 14, color: c.textSec, lineHeight: 1.7, margin: 0 }}>{b.steps[a].description}</p>
    </div>
    <Src s={b.source_slides} />
  </div>;
}

function DiagramBlock({ block: b }) {
  const [sel, setSel] = useState(null);
  const p = { pk: [200, 28], grade: [200, 130], student_name: [56, 130], course_name: [344, 130] };
  return <div className="bh" style={{ margin: "22px 0" }}>
    {b.title && <p style={{ fontSize: 14, fontWeight: 550, color: c.text, margin: "0 0 12px" }}>{b.title}</p>}
    <div style={{ background: c.surface, borderRadius: 8, border: `1px solid ${c.border}`, padding: "16px 20px" }}>
      <svg width="100%" viewBox="0 0 400 170" style={{ overflow: "visible" }}>
        {b.edges.map((e, i) => {
          const f = p[e.from], t = p[e.to]; if (!f || !t) return null;
          const d = e.style === "dashed";
          return <g key={i}>
            <line x1={f[0]} y1={f[1]+18} x2={t[0]} y2={t[1]-10} stroke={d ? c.red : c.textMut} strokeWidth={1} strokeDasharray={d ? "5,3" : "none"} opacity={0.5} />
            <text x={(f[0]+t[0])/2+(t[0]>f[0]?10:-10)} y={(f[1]+t[1])/2+10} fill={d ? c.red : c.textMut} fontSize={9.5} fontFamily="var(--s)" textAnchor="middle" opacity={0.6}>{e.label}</text>
          </g>;
        })}
        {b.nodes.map(n => {
          const pp = p[n.id]; if (!pp) return null;
          const fill = n.style==="highlight" ? "rgba(255,255,255,0.04)" : n.style==="muted" ? c.redBg : "rgba(255,255,255,0.02)";
          const stroke = n.style==="highlight" ? "rgba(255,255,255,0.12)" : n.style==="muted" ? "rgba(196,112,112,0.2)" : c.border;
          return <g key={n.id} onClick={() => setSel(sel===n.id?null:n.id)} style={{ cursor: "pointer" }}>
            <rect x={pp[0]-52} y={pp[1]-10} width={104} height={32} rx={6} fill={fill} stroke={stroke} strokeWidth={1} />
            <text x={pp[0]} y={pp[1]+5} fill={c.text} fontSize={11} fontFamily="var(--s)" textAnchor="middle" fontWeight={500}>{n.label}</text>
          </g>;
        })}
      </svg>
      {sel && b.nodes.find(n=>n.id===sel)?.description && <div style={{ marginTop: 10, padding: "10px 14px", background: "rgba(255,255,255,0.02)", borderRadius: 6, border: `1px solid ${c.border}`, fontSize: 13, color: c.textSec, lineHeight: 1.6 }}>{b.nodes.find(n=>n.id===sel).description}</div>}
    </div>
    <Src s={b.source_slides} />
  </div>;
}

function CodeBlock({ block: b }) {
  return <div className="bh" style={{ margin: "18px 0" }}>
    {b.title && <p style={{ fontSize: 13, fontWeight: 550, color: c.textSec, margin: "0 0 6px" }}>{b.title}</p>}
    <div style={{ background: "#111", borderRadius: 8, border: `1px solid ${c.borderSubtle}`, overflow: "hidden" }}>
      <div style={{ padding: "6px 14px", borderBottom: `1px solid ${c.borderSubtle}` }}>
        <span style={{ fontSize: 10, color: c.textMut, fontFamily: "var(--m)", textTransform: "uppercase", letterSpacing: "0.05em" }}>{b.language}</span>
      </div>
      <pre style={{ margin: 0, padding: "14px 16px", fontSize: 12.5, lineHeight: 1.7, color: "#aaa", fontFamily: "var(--m)", overflowX: "auto", whiteSpace: "pre" }}>{b.code}</pre>
    </div>
    {b.explanation && <p style={{ fontSize: 12.5, color: c.textMut, marginTop: 6, lineHeight: 1.6, fontStyle: "italic" }}>↳ {b.explanation}</p>}
    <Src s={b.source_slides} />
  </div>;
}

function FormulaBlock({ block: b }) {
  return <div className="bh" style={{ margin: "22px 0", padding: "20px", background: c.surface, borderRadius: 8, border: `1px solid ${c.border}`, textAlign: "center" }}>
    <div style={{ fontSize: 16, color: c.text, fontFamily: "var(--m)", padding: "8px 0", fontWeight: 500 }}>{b.latex}</div>
    {b.description && <p style={{ fontSize: 13, color: c.textSec, margin: "8px 0 0", lineHeight: 1.6, fontStyle: "italic" }}>{b.description}</p>}
    {b.variables?.length > 0 && <div style={{ display: "flex", gap: 20, justifyContent: "center", marginTop: 12, flexWrap: "wrap" }}>
      {b.variables.map((v, i) => <div key={i} style={{ display: "flex", alignItems: "center", gap: 6 }}>
        <span style={{ fontFamily: "var(--m)", fontSize: 12, color: c.text, fontWeight: 600 }}>{v.symbol}</span>
        <span style={{ fontSize: 11.5, color: c.textMut }}>{v.meaning}</span>
      </div>)}
    </div>}
    <Src s={b.source_slides} />
  </div>;
}

function InteractiveBlock({ block: b }) {
  const cfg = b.config;
  const [vals, setVals] = useState(Object.fromEntries(cfg.parameters.map(p => [p.variable, p.default])));
  const ev = (expr) => { try { return Math.round(new Function(...Object.keys(vals), `return ${expr}`)(...Object.values(vals))); } catch { return 0; } };
  return <div className="bh" style={{ margin: "26px 0", padding: "22px", borderRadius: 10, background: c.surface, border: `1px solid ${c.border}` }}>
    <p style={{ fontSize: 14, fontWeight: 600, color: c.text, margin: "0 0 3px" }}>{b.title}</p>
    <p style={{ fontSize: 13, color: c.textMut, margin: "0 0 18px", lineHeight: 1.5 }}>{b.description}</p>
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {cfg.parameters.map(p => <div key={p.variable}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
          <span style={{ fontSize: 12.5, color: c.textSec, fontWeight: 500 }}>{p.name}</span>
          <span style={{ fontSize: 13, fontWeight: 600, color: c.text, fontFamily: "var(--m)" }}>{vals[p.variable]}</span>
        </div>
        <input type="range" min={p.min} max={p.max} step={p.step} value={vals[p.variable]}
          onChange={e => setVals(prev => ({ ...prev, [p.variable]: Number(e.target.value) }))}
          style={{ width: "100%", height: 4, borderRadius: 2, appearance: "none", outline: "none", cursor: "pointer",
            background: `linear-gradient(to right, ${c.textMut} 0%, ${c.textMut} ${((vals[p.variable]-p.min)/(p.max-p.min))*100}%, rgba(255,255,255,0.04) ${((vals[p.variable]-p.min)/(p.max-p.min))*100}%, rgba(255,255,255,0.04) 100%)` }} />
      </div>)}
    </div>
    <div style={{ display: "grid", gridTemplateColumns: `repeat(${cfg.outputs.length}, 1fr)`, gap: 8, marginTop: 18 }}>
      {cfg.outputs.map((o, i) => <div key={i} style={{ background: "rgba(0,0,0,0.25)", borderRadius: 6, padding: "12px 14px", textAlign: "center" }}>
        <p style={{ fontSize: 10, color: c.textMut, margin: "0 0 4px", textTransform: "uppercase", letterSpacing: "0.04em", fontWeight: 500 }}>{o.label}</p>
        <p style={{ fontSize: 20, fontWeight: 650, color: c.text, margin: 0, fontFamily: "var(--m)" }}>{ev(o.expression).toLocaleString()}</p>
      </div>)}
    </div>
    <Src s={b.source_slides} />
  </div>;
}

const blockMap = { heading: HeadingBlock, text: TextBlock, callout: CalloutBlock, key_points: KeyPointsBlock, comparison: ComparisonBlock, timeline: TimelineBlock, diagram: DiagramBlock, code: CodeBlock, formula: FormulaBlock, interactive: InteractiveBlock };

function ReadingProgress() {
  const [p, setP] = useState(0);
  useEffect(() => {
    const el = document.querySelector('[data-scroll]');
    if (!el) return;
    const h = () => setP(Math.min(Math.max(el.scrollTop / (el.scrollHeight - el.clientHeight), 0), 1));
    el.addEventListener("scroll", h); return () => el.removeEventListener("scroll", h);
  }, []);
  return <div style={{ position: "fixed", top: 0, left: 0, width: `${p * 100}%`, height: 1.5, background: c.textMut, zIndex: 999, transition: "width 0.08s", opacity: 0.4 }} />;
}

export default function StudyPage() {
  return (
    <div style={{ width: "100%", height: "100vh", background: c.bg, fontFamily: "var(--s)", color: c.textSec, display: "flex", flexDirection: "column" }}>
      <style>{`
        @import url('https://api.fontshare.com/v2/css?f[]=satoshi@400,500,600,700&display=swap');
        @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&display=swap');
        :root { --s: 'Satoshi', -apple-system, sans-serif; --m: 'JetBrains Mono', monospace; }
        * { box-sizing: border-box; }
        ::-webkit-scrollbar { width: 5px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.05); border-radius: 3px; }
        .bh:hover .src { opacity: 1 !important; }
        input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; width: 14px; height: 14px; border-radius: 50%; background: ${c.text}; cursor: pointer; border: 2px solid ${c.bg}; }
      `}</style>
      <ReadingProgress />
      <div data-scroll style={{ flex: 1, overflowY: "auto", display: "flex", justifyContent: "center", padding: "0 24px" }}>
        <div style={{ width: "100%", maxWidth: 640, padding: "40px 0 120px" }}>
          <div style={{ marginBottom: 8 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 20 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 12, color: c.textMut, cursor: "pointer" }}>←</span>
                <span style={{ fontSize: 12, color: c.textMut }}>{mockStudy.folder}</span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ fontSize: 10.5, color: c.textMut, fontFamily: "var(--m)" }}>{mockStudy.totalSlides} slides</span>
                <span style={{ color: c.textMut }}>·</span>
                <span style={{ fontSize: 10.5, color: c.textMut, fontFamily: "var(--m)" }}>{mockStudy.language}</span>
              </div>
            </div>
            <p style={{ fontSize: 14, color: c.textMut, lineHeight: 1.7, margin: 0 }}>{mockStudy.summary}</p>
          </div>
          {mockStudy.blocks.map(b => { const C = blockMap[b.type]; return C ? <C key={b.id} block={b} /> : null; })}
        </div>
      </div>
    </div>
  );
}
