// Operational routes on Lakebase Postgres (database cordillera_ops, schema ops):
//  * reads  : synced tables ops.truck_health_snapshot / ops.failure_risk_scores / ops.failure_risk_drivers
//  * writes : ops.maintenance_actions (planner decisions), ops.scenarios (what-if), ops.alert_acknowledgements
import type { Application, Request } from 'express';
import { z } from 'zod';
import { compare, DEFAULT_BASELINE, type Baseline } from '../lib/whatif';

interface LakebaseApi {
  query(text: string, params?: unknown[]): Promise<{ rows: Record<string, unknown>[] }>;
}

export const REASON_CODES = [
  'RISK_CONFIRMED',
  'PARTS_UNAVAILABLE',
  'CREW_UNAVAILABLE',
  'PRODUCTION_PRIORITY',
  'RISK_ACCEPTED',
  'FALSE_ALARM',
  'SCHEDULED_WITH_PM',
] as const;

const ActionBody = z.object({
  truck_id: z.string().regex(/^T\d{3}$/),
  score_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
  decision: z.enum(['approve', 'reschedule', 'defer']),
  reason_code: z.enum(REASON_CODES),
  comment: z.string().max(500).optional(),
  scheduled_for: z.string().optional(),
  risk_score: z.number().min(0).max(1).optional(),
  usd_avoided_estimate: z.number().optional(),
  model_version: z.string().optional(),
});

const ScenarioBody = z.object({
  name: z.string().min(1).max(120),
  pm_interval_days: z.number().min(7).max(42),
  alert_action_rate: z.number().min(0).max(1),
  availability_target: z.number().min(0.7).max(0.99),
  baseline: z.record(z.string(), z.number()).optional(),
});

const AckBody = z.object({
  truck_id: z.string().regex(/^T\d{3}$/),
  score_date: z.string().optional(),
  risk_band: z.string().optional(),
  note: z.string().max(300).optional(),
});

/** Databricks Apps forwards the signed-in user's identity in these headers. */
export function currentUser(req: Request): string {
  return (
    (req.header('x-forwarded-email') as string) ||
    (req.header('x-forwarded-preferred-username') as string) ||
    (req.header('x-forwarded-user') as string) ||
    'local-dev-user'
  );
}

function fail(res: { status: (n: number) => { json: (b: unknown) => void } }, err: unknown, what: string) {
  console.error(`[ops] ${what} failed:`, err);
  res.status(500).json({ error: `${what} failed`, detail: (err as Error).message?.slice(0, 200) });
}

export function registerOpsRoutes(app: Application, lakebase: LakebaseApi) {
  // Prescriptive work queue: latest risk per truck + current status + latest planner decision
  // Workspace URL for Catalog Explorer deep links (read from the App runtime, never hard-coded).
  app.get('/api/ops/workspace', (_req, res) => {
    const raw = process.env.DATABRICKS_HOST ?? '';
    const host = raw ? (raw.startsWith('http') ? raw : `https://${raw}`).replace(/\/$/, '') : '';
    res.json({ host });
  });

  app.get('/api/ops/queue', async (req, res) => {
    try {
      const pit = typeof req.query.pit === 'string' && req.query.pit !== 'ALL' ? req.query.pit : null;
      const band = typeof req.query.band === 'string' && req.query.band !== 'ALL' ? req.query.band : null;
      const minUsd = Number(req.query.minUsd ?? 0) || 0;
      const { rows } = await lakebase.query(
        `SELECT s.priority_rank, s.truck_id, s.pit_id, s.score_date::text AS score_date, s.risk_score, s.risk_band,
                s.likely_failure_mode, s.usd_avoided_if_actioned, s.expected_unplanned_cost_usd, s.recommended_action,
                s.model_version, h.current_status, h.hours_since_pm, h.pm_overdue_days, h.open_work_orders,
                a.decision AS last_decision, a.reason_code AS last_reason, a.decided_by AS last_decided_by,
                a.decided_at AS last_decided_at
           FROM ops.failure_risk_scores s
           LEFT JOIN ops.truck_health_snapshot h ON h.truck_id = s.truck_id
           LEFT JOIN LATERAL (SELECT decision, reason_code, decided_by, decided_at FROM ops.maintenance_actions m
                               WHERE m.truck_id = s.truck_id AND NOT m.is_test ORDER BY decided_at DESC LIMIT 1) a ON true
          WHERE s.is_latest
            AND ($1::text IS NULL OR s.pit_id = $1)
            AND ($2::text IS NULL OR s.risk_band = $2)
            AND s.usd_avoided_if_actioned >= $3
          ORDER BY s.priority_rank`,
        [pit, band, minUsd],
      );
      res.json(rows);
    } catch (e) {
      fail(res, e, 'queue');
    }
  });

  // Low-latency truck lookup for the Truck Detail page
  app.get('/api/ops/truck/:id', async (req, res) => {
    try {
      const id = req.params.id;
      if (!/^T\d{3}$/.test(id)) {
        res.status(400).json({ error: 'invalid truck id' });
        return;
      }
      const [snap, score, drivers, actions, acks] = await Promise.all([
        lakebase.query('SELECT * FROM ops.truck_health_snapshot WHERE truck_id = $1', [id]),
        lakebase.query('SELECT * FROM ops.failure_risk_scores WHERE truck_id = $1 AND is_latest', [id]),
        lakebase.query(
          'SELECT driver_rank, feature, feature_label, unit, feature_value, shap_value, direction, explanation FROM ops.failure_risk_drivers WHERE truck_id = $1 AND is_latest ORDER BY driver_rank',
          [id],
        ),
        lakebase.query(
          'SELECT action_id, decision, reason_code, comment, scheduled_for, risk_score, decided_by, decided_at FROM ops.maintenance_actions WHERE truck_id = $1 AND NOT is_test ORDER BY decided_at DESC LIMIT 20',
          [id],
        ),
        lakebase.query('SELECT ack_id, risk_band, note, acknowledged_by, acknowledged_at FROM ops.alert_acknowledgements WHERE truck_id = $1 ORDER BY acknowledged_at DESC LIMIT 5', [id]),
      ]);
      if (!snap.rows.length) {
        res.status(404).json({ error: 'truck not found' });
        return;
      }
      res.json({ snapshot: snap.rows[0], score: score.rows[0] ?? null, drivers: drivers.rows, actions: actions.rows, acks: acks.rows });
    } catch (e) {
      fail(res, e, 'truck lookup');
    }
  });

  // Planner decision write-back
  app.post('/api/ops/actions', async (req, res) => {
    const parsed = ActionBody.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: 'invalid action', issues: parsed.error.issues });
      return;
    }
    try {
      const a = parsed.data;
      const { rows } = await lakebase.query(
        `INSERT INTO ops.maintenance_actions (truck_id, score_date, decision, reason_code, comment, scheduled_for,
            risk_score, usd_avoided_estimate, model_version, decided_by, source)
         VALUES ($1, $2::date, $3, $4, $5, $6::timestamptz, $7, $8, $9, $10, 'control_tower')
         RETURNING action_id, truck_id, decision, reason_code, decided_by, decided_at`,
        [a.truck_id, a.score_date ?? null, a.decision, a.reason_code, a.comment ?? null, a.scheduled_for ?? null,
          a.risk_score ?? null, a.usd_avoided_estimate ?? null, a.model_version ?? null, currentUser(req)],
      );
      res.status(201).json(rows[0]);
    } catch (e) {
      fail(res, e, 'decision write-back');
    }
  });

  // Decision audit trail
  app.get('/api/ops/actions', async (req, res) => {
    try {
      const limit = Math.min(Number(req.query.limit ?? 100) || 100, 500);
      const { rows } = await lakebase.query(
        `SELECT m.action_id, m.truck_id, s.pit_id, m.decision, m.reason_code, m.comment, m.risk_score,
                m.usd_avoided_estimate, m.model_version, m.decided_by, m.decided_at, m.source
           FROM ops.maintenance_actions m
           LEFT JOIN ops.truck_health_snapshot s ON s.truck_id = m.truck_id
          WHERE NOT m.is_test ORDER BY m.decided_at DESC LIMIT $1`,
        [limit],
      );
      res.json(rows);
    } catch (e) {
      fail(res, e, 'audit trail');
    }
  });

  app.post('/api/ops/ack', async (req, res) => {
    const parsed = AckBody.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: 'invalid acknowledgement' });
      return;
    }
    try {
      const a = parsed.data;
      const { rows } = await lakebase.query(
        `INSERT INTO ops.alert_acknowledgements (truck_id, score_date, risk_band, note, acknowledged_by)
         VALUES ($1, $2::date, $3, $4, $5) RETURNING ack_id, acknowledged_at`,
        [a.truck_id, a.score_date ?? null, a.risk_band ?? null, a.note ?? null, currentUser(req)],
      );
      res.status(201).json(rows[0]);
    } catch (e) {
      fail(res, e, 'acknowledgement');
    }
  });

  // What-if: compute (stateless) and save (write-back)
  app.post('/api/whatif/compute', (req, res) => {
    const parsed = ScenarioBody.omit({ name: true }).safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: 'invalid scenario', issues: parsed.error.issues });
      return;
    }
    const b: Baseline = { ...DEFAULT_BASELINE, ...(parsed.data.baseline ?? {}) };
    res.json(compare(b, parsed.data));
  });

  app.post('/api/ops/scenarios', async (req, res) => {
    const parsed = ScenarioBody.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: 'invalid scenario', issues: parsed.error.issues });
      return;
    }
    try {
      const s = parsed.data;
      const b: Baseline = { ...DEFAULT_BASELINE, ...(s.baseline ?? {}) };
      const result = compare(b, s);
      const { rows } = await lakebase.query(
        `INSERT INTO ops.scenarios (name, pm_interval_days, availability_target, alert_threshold, inputs, results,
            expected_failures_avoided, usd_impact, created_by)
         VALUES ($1, $2, $3, NULL, $4::jsonb, $5::jsonb, $6, $7, $8)
         RETURNING scenario_id, name, created_at`,
        [s.name, s.pm_interval_days, s.availability_target, JSON.stringify({ ...s, baseline: b }), JSON.stringify(result),
          result.failures_avoided_vs_baseline_per_month, result.usd_impact_per_year, currentUser(req)],
      );
      res.status(201).json({ ...rows[0], result });
    } catch (e) {
      fail(res, e, 'save scenario');
    }
  });

  app.get('/api/ops/scenarios', async (_req, res) => {
    try {
      const { rows } = await lakebase.query(
        `SELECT scenario_id, name, pm_interval_days, availability_target, expected_failures_avoided, usd_impact,
                (inputs->>'alert_action_rate')::float AS alert_action_rate,
                (results->'scenario'->>'physical_availability')::float AS physical_availability,
                created_by, created_at
           FROM ops.scenarios WHERE NOT is_test ORDER BY created_at DESC LIMIT 50`,
      );
      res.json(rows);
    } catch (e) {
      fail(res, e, 'list scenarios');
    }
  });
}
