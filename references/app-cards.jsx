import { useState } from "react";

const c = {
  bg: "#141414", surface: "#1a1a1a", surfaceHover: "#1e1e1e", border: "rgba(255,255,255,0.055)",
  text: "#e0e0e0", textSec: "#888", textMut: "#555",
  green: "#7aba8a", amber: "#c4a46c", red: "#c47070", cyan: "#7ab4ba", neutral: "#b8c4cc",
  greenBg: "rgba(122,186,138,0.06)", amberBg: "rgba(196,164,108,0.06)", redBg: "rgba(196,112,112,0.06)",
};

// ─── Data ───
const data = {
  root: [
    { id: "f1", type: "folder", name: "2026", count: 8 },
    { id: "f0", type: "folder", name: "2025", count: 12 },
  ],
  f1: [
    { id: "f2", type: "folder", name: "26.1", count: 8 },
  ],
  f0: [
    { id: "fx", type: "folder", name: "25.2", count: 7 },
    { id: "fy", type: "folder", name: "25.1", count: 5 },
  ],
  f2: [
    { id: "f3", type: "folder", name: "BD2", count: 3 },
    { id: "f4", type: "folder", name: "Redes", count: 2 },
    { id: "f5", type: "folder", name: "Eng. Software", count: 1 },
    { id: "f6", type: "folder", name: "Compiladores", count: 2 },
  ],
  f3: [
    { id: "s1", type: "study", title: "Database Normalization", summary: "Three normal forms and their application", slides: 30, lang: "EN", date: "Apr 7" },
    { id: "s2", type: "study", title: "Transactions & ACID", summary: "Atomicity, consistency, isolation, durability", slides: 22, lang: "EN", date: "Apr 2" },
    { id: "s3", type: "study", title: "Indexing Strategies", summary: "B-trees, hash indexes, query optimization", slides: 18, lang: "EN", date: "Mar 28" },
  ],
  f4: [
    { id: "s4", type: "study", title: "TCP/IP Protocol Stack", summary: "Layers, encapsulation, and data flow", slides: 35, lang: "PT", date: "Apr 5" },
    { id: "s5", type: "study", title: "DNS & Routing", summary: "Name resolution, BGP, OSPF basics", slides: 24, lang: "PT", date: "Mar 31" },
  ],
  f5: [
    { id: "s6", type: "study", title: "Design Patterns", summary: "GoF patterns with real examples", slides: 40, lang: "EN", date: "Apr 6" },
  ],
  f6: [
    { id: "s7", type: "study", title: "Lexical Analysis", summary: "Tokenization, regular expressions, DFAs", slides: 28, lang: "PT", date: "Apr 4" },
    { id: "s8", type: "study", title: "Parsing & Grammars", summary: "Context-free grammars, LL and LR parsing", slides: 32, lang: "PT", date: "Mar 29" },
  ],
};

const names = { root: "Library", f0: "2025", f1: "2026", f2: "26.1", f3: "BD2", f4: "Redes", f5: "Eng. Software", f6: "Compiladores", fx: "25.2", fy: "25.1" };

// ─── Folder Card ───
function FolderCard({ item, onClick }) {
  const [hov, setHov] = useState(false);
  return (
    <div onClick={onClick} onMouseEnter={() => setHov(true)} onMouseLeave={() => setHov(false)}
      style={{
        background: hov ? c.surfaceHover : c.surface, border: `1px solid ${hov ? "rgba(255,255,255,0.08)" : c.border}`,
        borderRadius: 12, padding: "20px", cursor: "pointer", transition: "all 0.2s",
        display: "flex", flexDirection: "column", justifyContent: "space-between", minHeight: 110,
      }}>
      <div>
        <div style={{ fontSize: 20, marginBottom: 10, opacity: 0.5 }}>📁</div>
        <p style={{ fontSize: 15, fontWeight: 600, color: c.text, margin: 0 }}>{item.name}</p>
      </div>
      <p style={{ fontSize: 11, color: c.textMut, margin: "8px 0 0", fontFamily: "var(--m)" }}>
        {item.count} {item.count === 1 ? "item" : "items"}
      </p>
    </div>
  );
}

// ─── Study Card ───
function StudyCard({ item, onClick }) {
  const [hov, setHov] = useState(false);
  return (
    <div onClick={onClick} onMouseEnter={() => setHov(true)} onMouseLeave={() => setHov(false)}
      style={{
        background: hov ? c.surfaceHover : c.surface, border: `1px solid ${hov ? "rgba(255,255,255,0.08)" : c.border}`,
        borderRadius: 12, padding: "20px", cursor: "pointer", transition: "all 0.2s",
        display: "flex", flexDirection: "column", justifyContent: "space-between", minHeight: 110,
      }}>
      <div>
        <p style={{ fontSize: 14.5, fontWeight: 600, color: c.text, margin: "0 0 4px", lineHeight: 1.3 }}>{item.title}</p>
        <p style={{ fontSize: 12.5, color: c.textMut, margin: 0, lineHeight: 1.5 }}>{item.summary}</p>
      </div>
      <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <span style={{ fontSize: 10.5, color: c.textMut, fontFamily: "var(--m)" }}>{item.slides} slides</span>
        <span style={{ color: c.textMut, fontSize: 10 }}>·</span>
        <span style={{ fontSize: 10.5, color: c.textMut, fontFamily: "var(--m)" }}>{item.lang}</span>
        <span style={{ color: c.textMut, fontSize: 10 }}>·</span>
        <span style={{ fontSize: 10.5, color: c.textMut, fontFamily: "var(--m)" }}>{item.date}</span>
      </div>
    </div>
  );
}

// ─── Breadcrumb ───
function Breadcrumb({ path, onNavigate }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 24 }}>
      {path.map((id, i) => (
        <div key={id} style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {i > 0 && <span style={{ fontSize: 11, color: c.textMut }}>/</span>}
          <span
            onClick={() => onNavigate(id)}
            style={{
              fontSize: 12, color: i === path.length - 1 ? c.textSec : c.textMut,
              fontWeight: i === path.length - 1 ? 500 : 400,
              cursor: i === path.length - 1 ? "default" : "pointer",
              transition: "color 0.15s",
            }}
            onMouseEnter={e => { if (i < path.length - 1) e.target.style.color = c.textSec; }}
            onMouseLeave={e => { if (i < path.length - 1) e.target.style.color = c.textMut; }}
          >
            {names[id] || id}
          </span>
        </div>
      ))}
    </div>
  );
}

// ─── Library Page ───
function LibraryPage({ onNavigateUpload }) {
  const [path, setPath] = useState(["root"]);
  const currentId = path[path.length - 1];
  const items = data[currentId] || [];
  const folders = items.filter(i => i.type === "folder");
  const studies = items.filter(i => i.type === "study");

  const navigateTo = (id) => setPath([...path, id]);
  const navigateToPath = (id) => {
    const idx = path.indexOf(id);
    if (idx >= 0) setPath(path.slice(0, idx + 1));
  };

  return (
    <div>
      {path.length > 1 && <Breadcrumb path={path} onNavigate={navigateToPath} />}

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 28 }}>
        <div>
          <h1 style={{ fontSize: 24, fontWeight: 700, color: c.text, margin: 0, letterSpacing: "-0.025em" }}>
            {path.length === 1 ? "Library" : names[currentId]}
          </h1>
          {path.length === 1 && <p style={{ fontSize: 13, color: c.textMut, margin: "4px 0 0" }}>Your folders and studies</p>}
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          {studies.length > 0 || folders.length === 0 ? (
            <button onClick={onNavigateUpload} style={{ fontSize: 12, color: c.bg, background: c.text, border: "none", borderRadius: 8, padding: "8px 16px", cursor: "pointer", fontFamily: "var(--s)", fontWeight: 600 }}>
              New study
            </button>
          ) : null}
          <button style={{ fontSize: 12, color: c.textSec, background: "transparent", border: `1px solid ${c.border}`, borderRadius: 8, padding: "8px 16px", cursor: "pointer", fontFamily: "var(--s)", fontWeight: 500 }}>
            New folder
          </button>
        </div>
      </div>

      {/* Folders Grid */}
      {folders.length > 0 && (
        <div style={{ marginBottom: studies.length > 0 ? 28 : 0 }}>
          {studies.length > 0 && <p style={{ fontSize: 11, fontWeight: 600, color: c.textMut, textTransform: "uppercase", letterSpacing: "0.06em", margin: "0 0 10px" }}>Folders</p>}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: 10 }}>
            {folders.map(f => <FolderCard key={f.id} item={f} onClick={() => navigateTo(f.id)} />)}
          </div>
        </div>
      )}

      {/* Studies Grid */}
      {studies.length > 0 && (
        <div>
          {folders.length > 0 && <p style={{ fontSize: 11, fontWeight: 600, color: c.textMut, textTransform: "uppercase", letterSpacing: "0.06em", margin: "0 0 10px" }}>Studies</p>}
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))", gap: 10 }}>
            {studies.map(s => <StudyCard key={s.id} item={s} onClick={() => {}} />)}
          </div>
        </div>
      )}

      {/* Empty */}
      {folders.length === 0 && studies.length === 0 && (
        <div style={{ textAlign: "center", padding: "60px 0" }}>
          <p style={{ fontSize: 14, color: c.textMut }}>This folder is empty</p>
          <p style={{ fontSize: 13, color: c.textMut, marginTop: 4 }}>Upload slides to create your first study</p>
        </div>
      )}
    </div>
  );
}

// ─── Upload Page ───
function UploadPage({ onBack }) {
  const [file, setFile] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [progress, setProgress] = useState(null);

  const simulate = () => {
    setGenerating(true);
    const steps = [
      { step: "parsing", pct: 0, msg: "Reading slides..." },
      { step: "parsing", pct: 40, msg: "Extracting images..." },
      { step: "parsing", pct: 100, msg: "30 slides found" },
      { step: "generating", pct: 10, msg: "Analyzing content..." },
      { step: "generating", pct: 40, msg: "Creating explanations..." },
      { step: "generating", pct: 70, msg: "Building interactive blocks..." },
      { step: "generating", pct: 95, msg: "Validating output..." },
      { step: "complete", pct: 100, msg: "Done" },
    ];
    steps.forEach((s, i) => setTimeout(() => setProgress(s), i * 1200));
  };

  const totalPct = progress ? (progress.step === "parsing" ? progress.pct * 0.4 : progress.step === "generating" ? 40 + progress.pct * 0.6 : 100) : 0;

  const stepState = (key) => {
    if (!progress) return "pending";
    const order = ["parsing", "generating", "complete"];
    const ci = order.indexOf(progress.step);
    const ki = order.indexOf(key);
    if (ki < ci) return "done";
    if (ki === ci) return progress.step === "complete" ? "done" : "active";
    return "pending";
  };

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 28 }}>
        <span onClick={onBack} style={{ fontSize: 12, color: c.textMut, cursor: "pointer" }}>← Back</span>
      </div>

      <h1 style={{ fontSize: 22, fontWeight: 700, color: c.text, margin: "0 0 4px", letterSpacing: "-0.02em" }}>New Study</h1>
      <p style={{ fontSize: 13, color: c.textMut, margin: "0 0 32px" }}>Upload lecture slides to generate interactive study material</p>

      {!generating ? (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 24 }}>
            {[["Folder", ["2026 / 26.1 / BD2", "2026 / 26.1 / Redes", "2026 / 26.1 / Eng. Software"]], ["Content language", ["English", "Português (BR)", "Español"]]].map(([label, opts]) => (
              <div key={label}>
                <label style={{ fontSize: 11.5, color: c.textMut, textTransform: "uppercase", letterSpacing: "0.05em", fontWeight: 600, display: "block", marginBottom: 6 }}>{label}</label>
                <select style={{ width: "100%", padding: "9px 12px", background: c.surface, border: `1px solid ${c.border}`, borderRadius: 8, color: c.text, fontSize: 13, fontFamily: "var(--s)", outline: "none", appearance: "none", cursor: "pointer" }}>
                  {opts.map(o => <option key={o}>{o}</option>)}
                </select>
              </div>
            ))}
          </div>

          <div
            onDragOver={e => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={e => { e.preventDefault(); setDragOver(false); setFile({ name: "Aula05_Normalizacao.pptx", size: 2400000 }); }}
            onClick={() => !file && setFile({ name: "Aula05_Normalizacao.pptx", size: 2400000 })}
            style={{
              border: `1.5px dashed ${dragOver ? c.textSec : c.border}`, borderRadius: 12,
              padding: file ? "18px 22px" : "52px 24px", textAlign: file ? "left" : "center",
              cursor: "pointer", transition: "all 0.2s", background: dragOver ? "rgba(255,255,255,0.015)" : "transparent",
            }}>
            {!file ? (
              <>
                <p style={{ fontSize: 14, color: c.textSec, margin: "0 0 4px" }}>Drop your slides here</p>
                <p style={{ fontSize: 12, color: c.textMut, margin: 0 }}>.pptx or .pdf — max 50MB</p>
              </>
            ) : (
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span style={{ fontSize: 13, color: c.text, fontWeight: 500 }}>{file.name}</span>
                  <span style={{ fontSize: 11, color: c.textMut, fontFamily: "var(--m)" }}>{(file.size / 1e6).toFixed(1)} MB</span>
                </div>
                <span onClick={e => { e.stopPropagation(); setFile(null); }} style={{ fontSize: 11, color: c.textMut, cursor: "pointer" }}>✕</span>
              </div>
            )}
          </div>

          {file && (
            <button onClick={simulate} style={{ marginTop: 20, width: "100%", padding: "11px", background: c.text, color: c.bg, border: "none", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer", fontFamily: "var(--s)" }}>
              Generate study
            </button>
          )}
        </>
      ) : (
        <div style={{ marginTop: 12 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 24 }}>
            <span style={{ fontSize: 13, color: c.text, fontWeight: 500 }}>Aula05_Normalizacao.pptx</span>
          </div>

          <div style={{ height: 3, background: "rgba(255,255,255,0.04)", borderRadius: 2, marginBottom: 24, overflow: "hidden" }}>
            <div style={{ height: "100%", borderRadius: 2, transition: "width 0.6s ease", background: progress?.step === "complete" ? c.green : c.textSec, width: `${totalPct}%` }} />
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            {[["parsing", "Parsing slides"], ["generating", "Generating content"], ["complete", "Complete"]].map(([key, label]) => {
              const st = stepState(key);
              return (
                <div key={key} style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
                  <div style={{
                    width: 20, height: 20, borderRadius: "50%", flexShrink: 0, marginTop: 1,
                    display: "flex", alignItems: "center", justifyContent: "center",
                    background: st === "done" ? c.green : "transparent",
                    border: st === "done" ? "none" : st === "active" ? `1.5px solid ${c.textSec}` : `1px solid ${c.border}`,
                    transition: "all 0.3s",
                  }}>
                    {st === "done" && <span style={{ fontSize: 10, color: c.bg }}>✓</span>}
                    {st === "active" && <div style={{ width: 6, height: 6, borderRadius: "50%", background: c.textSec, animation: "pulse 1.5s ease infinite" }} />}
                  </div>
                  <div>
                    <p style={{ fontSize: 13, fontWeight: 550, color: st === "pending" ? c.textMut : c.text, margin: 0, transition: "color 0.3s" }}>{label}</p>
                    {st === "active" && progress?.msg && <p style={{ fontSize: 12, color: c.textMut, margin: "2px 0 0", fontFamily: "var(--m)" }}>{progress.msg}</p>}
                    {st === "done" && key === "parsing" && <p style={{ fontSize: 12, color: c.textMut, margin: "2px 0 0", fontFamily: "var(--m)" }}>30 slides found</p>}
                  </div>
                </div>
              );
            })}
          </div>

          {progress?.step === "complete" && (
            <button style={{ marginTop: 28, width: "100%", padding: "11px", background: c.text, color: c.bg, border: "none", borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: "pointer", fontFamily: "var(--s)" }}>
              Open study →
            </button>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Settings ───
function SettingsPage({ onBack }) {
  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 28 }}>
        <span onClick={onBack} style={{ fontSize: 12, color: c.textMut, cursor: "pointer" }}>← Back</span>
      </div>

      <h1 style={{ fontSize: 22, fontWeight: 700, color: c.text, margin: "0 0 32px", letterSpacing: "-0.02em" }}>Settings</h1>

      {[
        { title: "Account", content: (
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <div style={{ width: 36, height: 36, borderRadius: "50%", background: "rgba(255,255,255,0.06)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14, color: c.textSec, fontWeight: 600 }}>E</div>
              <div>
                <p style={{ fontSize: 14, fontWeight: 550, color: c.text, margin: 0 }}>Estéfano</p>
                <p style={{ fontSize: 12, color: c.textMut, margin: "1px 0 0" }}>estefano@gmail.com</p>
              </div>
            </div>
            <span style={{ fontSize: 11, color: c.textMut, fontFamily: "var(--m)" }}>Google</span>
          </div>
        )},
        { title: "Usage — April 2026", content: (
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 10 }}>
              <span style={{ fontSize: 13, color: c.textSec }}>Studies created</span>
              <span style={{ fontSize: 13, fontWeight: 600, color: c.text, fontFamily: "var(--m)" }}>3 / 5</span>
            </div>
            <div style={{ height: 3, background: "rgba(255,255,255,0.04)", borderRadius: 2, overflow: "hidden" }}>
              <div style={{ height: "100%", width: "60%", background: c.amber, borderRadius: 2 }} />
            </div>
            <p style={{ fontSize: 11.5, color: c.textMut, margin: "8px 0 0" }}>Free plan · 2 studies remaining this month</p>
          </div>
        )},
        { title: "Preferences", content: (
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <div>
                <p style={{ fontSize: 13, color: c.text, margin: 0, fontWeight: 500 }}>Default content language</p>
                <p style={{ fontSize: 12, color: c.textMut, margin: "2px 0 0" }}>Language for generated study content</p>
              </div>
              <select style={{ padding: "6px 10px", background: c.bg, border: `1px solid ${c.border}`, borderRadius: 6, color: c.text, fontSize: 12, fontFamily: "var(--s)", outline: "none", appearance: "none", cursor: "pointer" }}>
                <option>English</option><option>Português (BR)</option><option>Español</option>
              </select>
            </div>
            <div style={{ height: 1, background: c.border }} />
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <div>
                <p style={{ fontSize: 13, color: c.text, margin: 0, fontWeight: 500 }}>Show source slides</p>
                <p style={{ fontSize: 12, color: c.textMut, margin: "2px 0 0" }}>Display slide references on hover</p>
              </div>
              <div style={{ width: 36, height: 20, borderRadius: 10, background: c.green, cursor: "pointer", padding: 2 }}>
                <div style={{ width: 16, height: 16, borderRadius: "50%", background: "#fff", marginLeft: 16 }} />
              </div>
            </div>
          </div>
        )},
        { title: "Plan", content: (
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div>
              <p style={{ fontSize: 14, fontWeight: 550, color: c.text, margin: 0 }}>Free</p>
              <p style={{ fontSize: 12, color: c.textMut, margin: "2px 0 0" }}>5 studies per month</p>
            </div>
            <button style={{ fontSize: 12, color: c.text, background: "transparent", border: `1px solid ${c.border}`, borderRadius: 8, padding: "8px 16px", cursor: "pointer", fontFamily: "var(--s)", fontWeight: 500 }}>Upgrade to Pro</button>
          </div>
        )},
      ].map(section => (
        <div key={section.title} style={{ marginBottom: 32 }}>
          <p style={{ fontSize: 11, fontWeight: 600, color: c.textMut, textTransform: "uppercase", letterSpacing: "0.06em", margin: "0 0 12px" }}>{section.title}</p>
          <div style={{ padding: "16px 18px", background: c.surface, borderRadius: 10, border: `1px solid ${c.border}` }}>{section.content}</div>
        </div>
      ))}
    </div>
  );
}

// ─── Sidebar ───
function Sidebar({ page, onNavigate }) {
  return (
    <div style={{ width: 200, flexShrink: 0, borderRight: `1px solid ${c.border}`, padding: "20px 12px", display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
      <div>
        <div style={{ padding: "0 10px", marginBottom: 28 }}>
          <p style={{ fontSize: 15, fontWeight: 700, color: c.text, margin: 0, letterSpacing: "-0.02em" }}>StudyApp</p>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          {[["library", "⊞", "Library"], ["settings", "⚙", "Settings"]].map(([id, icon, label]) => (
            <div key={id} onClick={() => onNavigate(id)}
              style={{
                display: "flex", alignItems: "center", gap: 8, padding: "8px 10px", borderRadius: 6,
                cursor: "pointer", transition: "background 0.15s",
                background: page === id ? "rgba(255,255,255,0.03)" : "transparent",
              }}
              onMouseEnter={e => e.currentTarget.style.background = "rgba(255,255,255,0.03)"}
              onMouseLeave={e => { if (page !== id) e.currentTarget.style.background = "transparent"; }}
            >
              <span style={{ fontSize: 13, color: c.textMut, width: 18, textAlign: "center" }}>{icon}</span>
              <span style={{ fontSize: 13, color: page === id ? c.text : c.textSec, fontWeight: 500 }}>{label}</span>
            </div>
          ))}
        </div>
      </div>
      <div style={{ padding: "0 10px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div style={{ width: 28, height: 28, borderRadius: "50%", background: "rgba(255,255,255,0.06)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 12, color: c.textSec, fontWeight: 600 }}>E</div>
          <span style={{ fontSize: 12, color: c.textSec }}>Estéfano</span>
        </div>
      </div>
    </div>
  );
}

// ─── App ───
export default function App() {
  const [page, setPage] = useState("library");

  return (
    <div style={{ width: "100%", height: "100vh", background: c.bg, fontFamily: "var(--s)", color: c.textSec, display: "flex" }}>
      <style>{`
        @import url('https://api.fontshare.com/v2/css?f[]=satoshi@400,500,600,700&display=swap');
        @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&display=swap');
        :root { --s: 'Satoshi', -apple-system, sans-serif; --m: 'JetBrains Mono', monospace; }
        * { box-sizing: border-box; }
        ::-webkit-scrollbar { width: 5px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.05); border-radius: 3px; }
        select { background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M0 0l5 6 5-6z' fill='%23555'/%3E%3C/svg%3E"); background-repeat: no-repeat; background-position: right 10px center; padding-right: 28px !important; }
        select option { background: #1a1a1a; color: #e0e0e0; }
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
      `}</style>

      <Sidebar page={page} onNavigate={setPage} />

      <div style={{ flex: 1, overflowY: "auto", display: "flex", justifyContent: "center", padding: "40px 32px" }}>
        <div style={{ width: "100%", maxWidth: 720 }}>
          {page === "library" && <LibraryPage onNavigateUpload={() => setPage("upload")} />}
          {page === "upload" && <UploadPage onBack={() => setPage("library")} />}
          {page === "settings" && <SettingsPage onBack={() => setPage("library")} />}
        </div>
      </div>
    </div>
  );
}
