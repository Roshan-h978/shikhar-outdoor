// Product details can be written "Title: explanation". Split them for display.
export function splitFeature(line) {
  const i = line.indexOf(":");
  if (i > 0 && i < 40) return { title: line.slice(0, i).trim(), text: line.slice(i + 1).trim() };
  return { title: line.trim(), text: "" };
}
