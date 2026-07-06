// Splits a compound prompt into separate questions so each becomes its own
// SQL query + answer. Conservative: real single questions are left intact.
const STARTER = /\b(what|which|how many|how|show|list|count|display|find|tell me|give me)\b/gi;

function clean(s: string): string {
  return s.trim().replace(/^[\s,.;]+|[\s,]*\band\b[\s,]*$/gi, "").trim();
}

export function splitQuestions(text: string): string[] {
  let chunks = text.split(/[\n;]+/);
  chunks = chunks.flatMap((c) => c.split(/(?<=\?)\s*/));
  const out: string[] = [];
  for (const c of chunks) {
    const s = c.trim();
    if (!s) continue;
    const bounds = [0];
    let m: RegExpExecArray | null;
    STARTER.lastIndex = 0;
    while ((m = STARTER.exec(s)) !== null) {
      if (m.index > 0) bounds.push(m.index);
    }
    bounds.push(s.length);
    for (let i = 0; i < bounds.length - 1; i++) {
      const part = clean(s.slice(bounds[i], bounds[i + 1]));
      if (part.replace(/[?.\s]/g, "").length > 2) out.push(part);
    }
  }
  return out.length ? out : [clean(text)];
}
