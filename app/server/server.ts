import { createApp, analytics, genie, lakebase, server, serving } from '@databricks/appkit';
import { aiSearch } from '@databricks/appkit/beta';
import { z } from 'zod';
import { askCopilot } from './lib/copilot';
import { registerOpsRoutes } from './routes/ops';

/** serving().invoke may return the payload directly or an ExecutionResult envelope {ok, data}. */
function unwrap(r: unknown): unknown {
  if (r && typeof r === 'object' && 'ok' in r) {
    const e = r as { ok: boolean; data?: unknown; status?: number; message?: string };
    if (!e.ok) throw new Error(`upstream ${e.status ?? ''}: ${(e.message ?? '').slice(0, 300)}`);
    return e.data;
  }
  return r;
}

const KB_COLUMNS = ['chunk_id', 'source_type', 'doc_id', 'doc_file', 'doc_title', 'section', 'section_number', 'content'];

createApp({
  plugins: [
    aiSearch({
      indexes: {
        default: { columns: KB_COLUMNS, queryType: 'hybrid', numResults: 10 },
      },
    }),
    analytics(),
    genie({ spaces: { default: process.env.DATABRICKS_GENIE_SPACE_ID ?? '' } }),
    lakebase(),
    server(),
    serving({
      endpoints: {
        llm: { env: 'DATABRICKS_SERVING_ENDPOINT_NAME' },
        risk: { env: 'DATABRICKS_RISK_ENDPOINT_NAME' },
      },
    }),
  ],
  onPluginsReady(appkit) {
    appkit.server.extend((app) => {
      registerOpsRoutes(app, appkit.lakebase);

      // Maintenance Copilot: AI Search retrieval + grounded LLM answer with citations
      const Ask = z.object({ question: z.string().min(3).max(1000) });
      app.post('/api/copilot/ask', async (req, res) => {
        const parsed = Ask.safeParse(req.body);
        if (!parsed.success) {
          res.status(400).json({ error: 'question is required' });
          return;
        }
        try {
          const out = await askCopilot(
            parsed.data.question,
            (q) => appkit.aiSearch.query('default', { queryText: q }),
            async (messages) => {
              // the endpoint accepts the OpenAI-style "system" role; the generated schema only lists user/assistant
              type LlmRequest = Parameters<ReturnType<typeof appkit.serving>['invoke']>[0];
              const r = await appkit.serving('llm').invoke({ messages, max_tokens: 1500 } as LlmRequest);
              const body = unwrap(r) as { choices?: { message?: { content?: string | { type?: string; text?: string }[] } }[] };
              const content = body?.choices?.[0]?.message?.content ?? '';
              // content may be a string or a list of blocks (reasoning + text)
              const text = typeof content === 'string' ? content : content.filter((b) => (b.type ?? 'text') === 'text').map((b) => b.text ?? '').join('\n');
              if (!text) console.warn('[copilot] unexpected LLM response shape:', JSON.stringify(r).slice(0, 900));
              return text;
            },
          );
          res.json(out);
        } catch (e) {
          console.error('[copilot] failed', e);
          res.status(502).json({ error: 'Copilot unavailable', detail: (e as Error).message?.slice(0, 200) });
        }
      });

      // Real-time score from the apm-failure-risk Model Serving endpoint (champion model)
      const Score = z.object({ features: z.record(z.string(), z.number().nullable()) });
      app.post('/api/risk/score', async (req, res) => {
        const parsed = Score.safeParse(req.body);
        if (!parsed.success) {
          res.status(400).json({ error: 'features are required' });
          return;
        }
        try {
          const t0 = Date.now();
          const r = await appkit.serving('risk').invoke({ dataframe_records: [parsed.data.features] });
          res.json({ result: unwrap(r), latency_ms: Date.now() - t0 });
        } catch (e) {
          res.status(502).json({ error: 'Serving endpoint unavailable', detail: (e as Error).message?.slice(0, 200) });
        }
      });
    });
  },
}).catch(console.error);
