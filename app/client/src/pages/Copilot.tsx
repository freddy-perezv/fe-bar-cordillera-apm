import { Button, Textarea } from '@databricks/appkit-ui/react';
import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router';
import { api, PageHeader, Section } from '../components/ui';
import { brand } from '../theme';

interface Source { tag: string; doc_id: string; doc_file: string; title: string; section: string; source_type: string; score: number }
interface Answer { answer: string; not_found: boolean; citations: string[]; sources: Source[]; latency_ms: { total: number } }
interface Turn { q: string; a?: Answer; error?: string }

const SUGGESTIONS = [
  'What are the warning and alarm limits for hydraulic pressure?',
  'How do I confirm a cooling system degradation before pulling the truck?',
  'What should the operator do when brake temperature exceeds 280 °C on a downhill ramp?',
  'What happens to failure risk when a 500 h PM is overdue?',
  'How long did past transmission repairs keep trucks down?',
  'What is the procedure to replace a crusher liner?',
];

function renderAnswer(text: string) {
  // highlight inline citations like [CM-HYD-001 §3.2]
  const parts = text.split(/(\[(?:CM-[A-Z]+-\d{3}(?:\s*§\s*[\d.]+)?|WO-\d+)\])/g);
  return parts.map((p, i) =>
    /^\[(CM-|WO-)/.test(p) ? <mark key={i} className="px-1 rounded" style={{ background: '#F3E6DA', color: brand.copperText }}>{p}</mark> : <span key={i}>{p}</span>,
  );
}

export function Copilot() {
  const [params] = useSearchParams();
  const [q, setQ] = useState(params.get('q') ?? '');
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  useEffect(() => endRef.current?.scrollIntoView({ behavior: 'smooth' }), [turns]);

  async function ask(question: string) {
    if (!question.trim() || busy) return;
    setBusy(true);
    setTurns((t) => [...t, { q: question }]);
    setQ('');
    try {
      const a = await api<Answer>('/api/copilot/ask', { method: 'POST', body: JSON.stringify({ question }) });
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x)));
    } catch (e) {
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, error: (e as Error).message } : x)));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4 max-w-5xl">
      <PageHeader title="Maintenance Copilot" subtitle="Answers only from Cordillera's maintenance manuals, SOPs and work-order history — with citations. If the manuals don't cover it, it says so." />
      <Section title="Suggested questions">
        <div className="flex flex-wrap gap-2">
          {SUGGESTIONS.map((s) => <Button key={s} variant="outline" size="sm" onClick={() => void ask(s)} disabled={busy}>{s}</Button>)}
        </div>
      </Section>
      <div className="space-y-4" aria-live="polite">
        {turns.map((t, i) => (
          <div key={i} className="space-y-2">
            <div className="ml-auto max-w-[80%] p-3 rounded-lg text-sm" style={{ background: brand.navy, color: '#fff' }}>{t.q}</div>
            {!t.a && !t.error && <div className="p-3 rounded-lg text-sm bg-white" role="status">Searching manuals and drafting a grounded answer…</div>}
            {t.error && <div role="alert" className="p-3 rounded-lg text-sm" style={{ background: '#F6E1DE', color: brand.critical }}>Copilot unavailable: {t.error}</div>}
            {t.a && (
              <div className="p-4 rounded-lg bg-white shadow-sm text-sm" style={{ borderLeft: `4px solid ${t.a.not_found ? brand.warning : brand.copper}` }}>
                {t.a.not_found && <div className="text-xs font-semibold uppercase mb-2" style={{ color: '#7A5410' }}>Not found in manuals</div>}
                <div className="whitespace-pre-wrap leading-relaxed">{renderAnswer(t.a.answer)}</div>
                {t.a.sources.length > 0 && (
                  <div className="mt-3 pt-3" style={{ borderTop: '1px solid #E1EAEF' }}>
                    <div className="text-xs font-semibold mb-1" style={{ color: brand.slate }}>Sources</div>
                    <ul className="text-xs space-y-1">
                      {t.a.sources.map((s) => (
                        <li key={s.tag}><span className="font-semibold" style={{ color: brand.copperText }}>[{s.tag}]</span> {s.title} — {s.section}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <div className="text-xs mt-2" style={{ color: brand.slate }}>{t.a.latency_ms.total} ms · AI Search hybrid retrieval + Claude on Databricks Model Serving</div>
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>
      <form className="flex gap-2 items-end" onSubmit={(e) => { e.preventDefault(); void ask(q); }}>
        <Textarea aria-label="Ask the Maintenance Copilot" value={q} onChange={(e) => setQ(e.target.value)} rows={2} placeholder="Ask about alarm limits, troubleshooting steps, PM tasks, safety…"
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void ask(q); } }} />
        <Button type="submit" disabled={busy || !q.trim()}>{busy ? 'Thinking…' : 'Ask'}</Button>
      </form>
      <p className="text-xs" style={{ color: brand.slate }}>Synthetic manuals for a fictional mine. Evaluated with MLflow (groundedness, relevance, correctness, citation accuracy) — see evidence/09_rag_eval_results.csv.</p>
    </div>
  );
}
