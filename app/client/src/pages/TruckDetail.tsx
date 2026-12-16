import { Button, Input, Label, LineChart, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, Textarea, useAnalyticsQuery } from '@databricks/appkit-ui/react';
import { sql } from '@databricks/appkit-ui/js';
import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';
import { api, str, KpiTile, LoadState, PageHeader, RiskBadge, Section, SimulatedNote, Table } from '../components/ui';
import { brand, num, pct, usd } from '../theme';

const REASONS = ['RISK_CONFIRMED', 'SCHEDULED_WITH_PM', 'PARTS_UNAVAILABLE', 'CREW_UNAVAILABLE', 'PRODUCTION_PRIORITY', 'RISK_ACCEPTED', 'FALSE_ALARM'];
const SENSORS: { key: string; label: string }[] = [
  { key: 'hyd_press_bar', label: 'Hydraulic pressure (bar)' },
  { key: 'coolant_c', label: 'Coolant temp (°C)' },
  { key: 'trans_temp_c', label: 'Transmission oil temp (°C)' },
  { key: 'brake_temp_c', label: 'Brake temp (°C)' },
  { key: 'vibration_rms', label: 'Vibration RMS (mm/s)' },
];

type Rec = Record<string, unknown>;
interface TruckPayload { snapshot: Rec; score: Rec | null; drivers: Rec[]; actions: Rec[]; acks: Rec[] }

export function TruckDetail() {
  const { id = 'T001' } = useParams();
  const [data, setData] = useState<TruckPayload | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sensor, setSensor] = useState('hyd_press_bar');
  const [decision, setDecision] = useState<'approve' | 'reschedule' | 'defer'>('approve');
  const [reason, setReason] = useState('RISK_CONFIRMED');
  const [comment, setComment] = useState('');
  const [when, setWhen] = useState('');
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [live, setLive] = useState<{ score: number; band: string; ms: number } | null>(null);

  const tel = useAnalyticsQuery('truck_telemetry', { truck_id: sql.string(id) });
  const wos = useAnalyticsQuery('truck_work_orders', { truck_id: sql.string(id) });
  const feats = useAnalyticsQuery('truck_features_latest', { truck_id: sql.string(id) });

  const load = useCallback(() => {
    setErr(null);
    api<TruckPayload>(`/api/ops/truck/${id}`).then(setData).catch((e: Error) => setErr(e.message));
  }, [id]);
  useEffect(load, [load]);

  const s = data?.snapshot;
  const sc = data?.score;

  async function submit() {
    setSaving(true);
    setMsg(null);
    try {
      const r = await api<Rec>('/api/ops/actions', {
        method: 'POST',
        body: JSON.stringify({
          truck_id: id, decision, reason_code: reason, comment: comment || undefined,
          scheduled_for: when ? new Date(when).toISOString() : undefined,
          score_date: sc?.score_date ? str(sc.score_date).slice(0, 10) : undefined,
          risk_score: sc?.risk_score != null ? Number(sc.risk_score) : undefined,
          usd_avoided_estimate: sc?.usd_avoided_if_actioned != null ? Number(sc.usd_avoided_if_actioned) : undefined,
          model_version: sc?.model_version ? str(sc.model_version) : undefined,
        }),
      });
      setMsg(`Saved decision #${str(r.action_id)} (${decision}) — written to Lakebase ops.maintenance_actions.`);
      setComment('');
      load();
    } catch (e) {
      setMsg(`Could not save: ${(e as Error).message}`);
    } finally {
      setSaving(false);
    }
  }

  async function scoreNow() {
    const row = feats.data?.[0] as Rec | undefined;
    if (!row) return;
    const features: Record<string, number | null> = {};
    for (const [k, v] of Object.entries(row)) if (k !== 'truck_id' && k !== 'hour_ts') features[k] = v == null ? null : Number(v);
    try {
      const r = await api<{ result: { predictions?: Rec[] } | Rec; latency_ms: number }>('/api/risk/score', { method: 'POST', body: JSON.stringify({ features }) });
      const pred = ((r.result as { predictions?: Rec[] }).predictions ?? [])[0] ?? {};
      setLive({ score: Number(pred.risk_score), band: str(pred.risk_band), ms: r.latency_ms });
    } catch (e) {
      setMsg(`Real-time scoring unavailable: ${(e as Error).message}`);
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title={`Truck ${id}`}
        subtitle={s ? `${str(s.pit_id)} · ${str(s.model_class)} · commissioned ${str(s.commissioning_year)} · status ${str(s.current_status).replace('_', ' ')}` : 'Loading…'}
        actions={<Link to="/" className="text-sm underline" style={{ color: brand.copperText }}>← Back to control tower</Link>}
      />
      <LoadState loading={!data && !err} error={err}>
        <div className="grid grid-cols-2 md:grid-cols-6 gap-4">
          <KpiTile label="P(major failure ≤72 h)" value={pct(sc?.risk_score, 0)} sub={<RiskBadge band={str(sc?.risk_band ?? 'low')} />} tone={sc?.risk_band === 'high' ? 'bad' : sc?.risk_band === 'medium' ? 'warn' : 'good'} />
          <KpiTile label="Likely failure mode" value={<span className="text-lg">{str(sc?.likely_failure_mode ?? '—').replace('_', ' ')}</span>} />
          <KpiTile label="USD avoided if actioned" value={usd(sc?.usd_avoided_if_actioned)} tone="accent" sub="simulated" />
          <KpiTile label="Hours since PM" value={num(s?.hours_since_pm)} sub={`${num(s?.pm_overdue_days, 1)} d overdue`} />
          <KpiTile label="Availability (30 d)" value={pct(s?.availability_30d)} />
          <KpiTile label="Real-time score" value={live ? pct(live.score, 0) : '—'} sub={live ? `apm-failure-risk · ${live.ms} ms` : <Button size="sm" variant="outline" onClick={() => void scoreNow()} disabled={!feats.data?.length}>Score now</Button>} />
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 mt-4">
          <div className="xl:col-span-7 space-y-4">
            <Section title="Telemetry — last 7 days (hourly mean) with risk score"
              right={
                <Select value={sensor} onValueChange={setSensor}>
                  <SelectTrigger className="w-60 h-8" aria-label="Sensor"><SelectValue /></SelectTrigger>
                  <SelectContent>{SENSORS.map((x) => <SelectItem key={x.key} value={x.key}>{x.label}</SelectItem>)}</SelectContent>
                </Select>
              }>
              <LoadState loading={tel.loading} error={tel.error} empty={!tel.data?.length}>
                <LineChart data={(tel.data ?? []).map((r) => ({ hour: str(r.hour_ts).slice(5, 16).replace('T', ' '), value: Number((r as Rec)[sensor]) }))}
                  xKey="hour" yKey="value" height={220} colors={[brand.navy]} ariaLabel={`${sensor} last 7 days`} />
                <LineChart data={(tel.data ?? []).map((r) => ({ hour: str(r.hour_ts).slice(5, 16).replace('T', ' '), risk: Number(r.risk_score) * 100 }))}
                  xKey="hour" yKey="risk" height={140} colors={[brand.critical]} ariaLabel="Risk score last 7 days" valueFormatter={(v) => `${Number(v).toFixed(0)}%`} />
              </LoadState>
            </Section>
            <Section title="Work orders (CMMS)">
              <LoadState loading={wos.loading} error={wos.error} empty={!wos.data?.length}>
                <Table caption="Open and recent work orders" rows={(wos.data ?? []) as Rec[]} rowKey={(r) => str(r.wo_id)} columns={[
                  { key: 'wo_id', header: 'WO' }, { key: 'wo_type', header: 'Type' }, { key: 'priority', header: 'P', align: 'right' },
                  { key: 'status', header: 'Status' }, { key: 'failure_code', header: 'Failure code' },
                  { key: 'opened_ts', header: 'Opened', render: (r) => str(r.opened_ts ?? '').slice(0, 16).replace('T', ' ') },
                  { key: 'duration_hours', header: 'Hours', align: 'right', render: (r) => num(r.duration_hours, 1) },
                ]} />
              </LoadState>
            </Section>
          </div>
          <div className="xl:col-span-5 space-y-4">
            <Section title="Why this truck? Top 3 risk drivers (SHAP)" note="TreeSHAP contribution of each feature to the champion model's log-odds at the scored hour.">
              <ol className="space-y-3">
                {(data?.drivers ?? []).map((d) => {
                  const up = d.direction === 'raises_risk';
                  const w = Math.min(100, Math.abs(Number(d.shap_value)) * 60);
                  return (
                    <li key={str(d.driver_rank)}>
                      <div className="text-sm font-medium" style={{ color: brand.navy }}>{str(d.driver_rank)}. {str(d.explanation)}</div>
                      <div className="h-2 rounded mt-1" style={{ background: '#E1EAEF' }} aria-hidden>
                        <div className="h-2 rounded" style={{ width: `${w}%`, background: up ? brand.critical : brand.success }} />
                      </div>
                      <div className="text-xs mt-0.5" style={{ color: brand.slate }}>{str(d.feature)} · SHAP {Number(d.shap_value).toFixed(3)}</div>
                    </li>
                  );
                })}
              </ol>
              <Link to={`/copilot?q=${encodeURIComponent(`How do I troubleshoot ${str(sc?.likely_failure_mode ?? 'this failure').replace('_', ' ')} on a haul truck?`)}`}
                className="text-sm underline mt-3 inline-block" style={{ color: brand.copperText }}>Ask the Maintenance Copilot about this failure mode →</Link>
            </Section>
            <Section title="Planner decision (write-back)" note="Stored in Lakebase ops.maintenance_actions with your identity and timestamp; landed to Delta for audit.">
              <div className="space-y-3">
                <div role="radiogroup" aria-label="Decision" className="flex gap-2">
                  {(['approve', 'reschedule', 'defer'] as const).map((d) => (
                    <Button key={d} role="radio" aria-checked={decision === d} variant={decision === d ? 'default' : 'outline'} size="sm" onClick={() => setDecision(d)}>{d}</Button>
                  ))}
                </div>
                <div>
                  <Label htmlFor="reason">Reason code</Label>
                  <Select value={reason} onValueChange={setReason}>
                    <SelectTrigger id="reason"><SelectValue /></SelectTrigger>
                    <SelectContent>{REASONS.map((r) => <SelectItem key={r} value={r}>{r}</SelectItem>)}</SelectContent>
                  </Select>
                </div>
                <div>
                  <Label htmlFor="when">Schedule for (optional)</Label>
                  <Input id="when" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
                </div>
                <div>
                  <Label htmlFor="comment">Comment</Label>
                  <Textarea id="comment" value={comment} onChange={(e) => setComment(e.target.value)} maxLength={500} placeholder="e.g. hose kit staged, bay 2 at 14:00" />
                </div>
                <Button onClick={() => void submit()} disabled={saving}>{saving ? 'Saving…' : 'Save decision'}</Button>
                {msg && <p role="status" className="text-sm" style={{ color: msg.startsWith('Saved') ? brand.success : brand.critical }}>{msg}</p>}
              </div>
            </Section>
            <Section title="Decision history">
              <LoadState loading={!data} empty={!data?.actions.length} emptyText="No decisions recorded for this truck yet.">
                <Table caption="Decision history" rows={data?.actions ?? []} rowKey={(r) => str(r.action_id)} columns={[
                  { key: 'decided_at', header: 'When', render: (r) => str(r.decided_at).slice(0, 16).replace('T', ' ') },
                  { key: 'decision', header: 'Decision' }, { key: 'reason_code', header: 'Reason' }, { key: 'decided_by', header: 'By' },
                ]} />
              </LoadState>
            </Section>
          </div>
        </div>
      </LoadState>
      <SimulatedNote />
    </div>
  );
}
