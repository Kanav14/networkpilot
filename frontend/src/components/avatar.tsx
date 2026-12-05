const HUES = [95, 28, 200, 48, 12, 160];

export function Avatar({ name, size = 28 }: { name: string; size?: number }) {
  const initials =
    name.replace(/[^\p{L}\s]/gu, "").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w.charAt(0).toUpperCase()).join("") || "?";
  let h = 0;
  for (const ch of name) h = (h * 31 + ch.charCodeAt(0)) % 997;
  const hue = HUES[h % HUES.length];
  return (
    <span
      aria-hidden
      className="inline-flex shrink-0 items-center justify-center rounded-full font-medium"
      style={{ width: size, height: size, fontSize: size * 0.38, background: `hsl(${hue} 22% 86%)`, color: `hsl(${hue} 35% 26%)` }}
    >
      {initials}
    </span>
  );
}
