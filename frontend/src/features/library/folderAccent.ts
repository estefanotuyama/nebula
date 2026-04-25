export type FolderAccent = {
  card: string
  glow: string
  icon: string
}

const PALETTE: FolderAccent[] = [
  {
    card: "border-nebula-violet/20 bg-nebula-violet-bg",
    glow: "bg-nebula-violet/20",
    icon: "text-nebula-violet",
  },
  {
    card: "border-nebula-cyan/20 bg-nebula-cyan-bg",
    glow: "bg-nebula-cyan/20",
    icon: "text-nebula-cyan",
  },
  {
    card: "border-nebula-emerald/20 bg-nebula-emerald-bg",
    glow: "bg-nebula-emerald/20",
    icon: "text-nebula-emerald",
  },
  {
    card: "border-nebula-amber/25 bg-nebula-amber-bg",
    glow: "bg-nebula-amber/20",
    icon: "text-nebula-amber",
  },
  {
    card: "border-nebula-rose/20 bg-nebula-rose-bg",
    glow: "bg-nebula-rose/20",
    icon: "text-nebula-rose",
  },
]

function hashId(id: string): number {
  let h = 0
  for (let i = 0; i < id.length; i++) {
    h = (h * 31 + id.charCodeAt(i)) | 0
  }
  return Math.abs(h)
}

export function folderAccent(id: string): FolderAccent {
  return PALETTE[hashId(id) % PALETTE.length]
}
