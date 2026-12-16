// Maintenance Copilot — same contract and prompt as src/rag/copilot.py (the version MLflow evaluates):
// AI Search hybrid retrieval over gold.maintenance_knowledge_index -> grounded generation with inline
// citations -> explicit "not found in manuals" state.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
function loadPrompt(): string {
  for (const p of [join(here, 'copilot_prompt.md'), join(here, 'lib', 'copilot_prompt.md'), join(process.cwd(), 'server', 'lib', 'copilot_prompt.md')]) {
    try {
      return readFileSync(p, 'utf8');
    } catch {
      /* try next */
    }
  }
  throw new Error('copilot_prompt.md not found');
}
export const PROMPT = loadPrompt();
export const NOT_FOUND = 'not found in manuals';
const TAG_RE = /\[((?:CM-[A-Z]+-\d{3}(?:\s*§\s*[\d.]+)?)|(?:WO-\d+))\]/g;

export interface RetrievedDoc {
  tag: string;
  doc_id: string;
  doc_file: string;
  title: string;
  section: string;
  source_type: string;
  score: number;
  content: string;
}

export interface CopilotAnswer {
  answer: string;
  not_found: boolean;
  citations: string[];
  sources: RetrievedDoc[];
  latency_ms: { retrieval: number; generation: number; total: number };
}

type Row = Record<string, unknown>;
export type SearchFn = (q: string) => Promise<{ results: { score: number; data: Row }[] }>;
export type LlmFn = (messages: { role: string; content: string }[]) => Promise<string>;

const txt = (v: unknown, d = ''): string => (v === null || v === undefined ? d : typeof v === 'object' ? JSON.stringify(v) : String(v as string | number));

export function toDoc(r: { score: number; data: Row }): RetrievedDoc {
  const d = r.data;
  const sourceType = txt(d.source_type, 'manual');
  const docId = txt(d.doc_id, '');
  const tag = sourceType === 'work_order' ? docId : `${docId} §${txt(d.section_number, '')}`;
  return {
    tag,
    doc_id: docId,
    doc_file: txt(d.doc_file, ''),
    title: txt(d.doc_title, ''),
    section: txt(d.section, ''),
    source_type: sourceType,
    score: Number(r.score ?? 0),
    content: txt(d.content, ''),
  };
}

export function extractCitations(text: string): string[] {
  const out = new Set<string>();
  for (const m of text.matchAll(TAG_RE)) out.add(m[1].replace(/\s+/g, ''));
  return [...out].sort();
}

export async function askCopilot(question: string, search: SearchFn, llm: LlmFn): Promise<CopilotAnswer> {
  const t0 = Date.now();
  const res = await search(question);
  const docs = res.results.map(toDoc);
  const t1 = Date.now();
  const context = docs.length ? docs.map((d) => `[${d.tag}]\n${d.content}`).join('\n\n') : '(no passages)';
  const text = await llm([
    { role: 'system', content: PROMPT },
    { role: 'user', content: `CONTEXT:\n${context}\n\nQUESTION: ${question}` },
  ]);
  const t2 = Date.now();
  const citations = extractCitations(text);
  const citedIds = new Set(citations.map((c) => c.split('§')[0]));
  return {
    answer: text,
    not_found: text.toLowerCase().includes(NOT_FOUND),
    citations,
    sources: docs.filter((d) => citedIds.has(d.doc_id)),
    latency_ms: { retrieval: t1 - t0, generation: t2 - t1, total: t2 - t0 },
  };
}
