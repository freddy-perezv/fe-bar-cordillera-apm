import { Button, Input, Label, useAnalyticsQuery } from '@databricks/appkit-ui/react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, str, KpiTile, LoadState, PageHeader, Section, SimulatedNote, Table } from '../components/ui';
import { brand, num, pct, usd } from '../theme';

type Rec = Record<string, unknown>;
interface Cmp {
  baseline: Rec; scenario: Rec; delta_availability_pts: number; failures_avoided_vs_baseline_per_month: number;
  usd_impact_per_month: number; usd_impact_per_year: number; availability_gap_pts: number; meets_target: boolean; label: string;
}

function Slider({ id, label, value, min, max, step, onChange, fmt }: {
  id: string; label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void; fmt: (v: number) => string;
}) {
  return (
    <div>
      <div className="flex justify-between">
        <Label htmlFor={id}>{label}</Label>
        <span className="text-sm font-semibold tabular-nums" style={{ color: brand.navy }}>{fmt(value)}</span>
      </div>
      <input id={id} type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))}
        className="w-full mt-2" style={{ accentColor: brand.copper }} aria-valuetext={fmt(value)} />
      <div className="flex justify-between text-xs" style={{ color: brand.slate }}><span>{fmt(min)}</span><span>{fmt(max)}</span></div>
    </div>
  );
}

export function WhatIf() {
  const base = useAnalyticsQuery('whatif_baseline', {});
  const [interval, setInterval] = useState(21);
  const [action, setAction] = useState(0.7);
  const [target, setTarget] = useState(0.93);
  const [name, setName] = useState('Pilot scenario');
  const [res, setRes] = useState<Cmp | null>(null);
  const [saved, setSaved] = useState<Rec[] | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const baseline = useMemo(() => {
    const b = base.data?.[0] as Rec | undefined;
    if (!b) return undefined;
    const out: Record<string, number> = {};
    for (const [k, v] of Object.entries(b)) if (v != null && !Number.isNaN(Number(v))) out[k] = Number(v);
    return out;
  }, [base.data]);

  useEffect(() => {
    if (!baseline) return;
    const t = setTimeout(() => {
      api<Cmp>('/api/whatif/compute', { method: 'POST', body: JSON.stringify({ pm_interval_days: interval, alert_action_rate: action, availability_target: target, baseline }) })
        .then(setRes).catch((e: Error) => setMsg(e.message));
    }, 150);
    return () => clearTimeout(t);
  }, [interval, action, target, baseline]);

  const loadSaved = useCallback(() => { api<Rec[]>('/api/ops/scenarios').then(setSaved).catch(() => setSaved([])); }, []);
  useEffect(loadSaved, [loadSaved]);

  async function save() {
    setMsg(null);
    try {
      const r = await api<Rec>('/api/ops/scenarios', { method: 'POST', body: JSON.stringify({ name, pm_interval_days: interval, alert_action_rate: action, availability_target: target, baseline }) });
      setMsg(`Saved scenario #${str(r.scenario_id)} to Lakebase ops.scenarios.`);
      loadSaved();
    } catch (e) {
      setMsg(`Could not save: ${(e as Error).message}`);
    }
  }

  const sc = res?.scenario;
  return (
    <div className="space-y-4">
      <PageHeader title="What-if Scenario Simulator" subtitle="Change the PM interval and how many model alerts planners act on; see expected failures avoided, availability and USD impact versus today's baseline." />
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-4 space-y-4">
          <Section title="Levers">
            <LoadState loading={base.loading} error={base.error}>
              <div className="space-y-6">
                <Slider id="pm" label="PM interval (days)" value={interval} min={10} max={35} step={1} onChange={setInterval} fmt={(v) => `${v} d`} />
                <Slider id="act" label="Alerts actioned by planners" value={action} min={0} max={1} step={0.05} onChange={setAction} fmt={(v) => pct(v, 0)} />
                <Slider id="tgt" label="Availability target" value={target} min={0.88} max={0.97} step={0.005} onChange={setTarget} fmt={(v) => pct(v, 1)} />
                <div>
                  <Label htmlFor="sname">Scenario name</Label>
                  <Input id="sname" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />
                </div>
                <Button onClick={() => void save()} disabled={!res}>Save scenario</Button>
                {msg && <p role="status" className="text-sm" style={{ color: msg.startsWith('Saved') ? brand.success : brand.critical }}>{msg}</p>}
              </div>
            </LoadState>
          </Section>
          <Section title="Calibrated baseline (from gold tables + champion model)">
            {baseline && (
              <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                <dt style={{ color: brand.slate }}>Major failures / month</dt><dd className="text-right">{num(baseline.major_failures_per_month, 1)}</dd>
                <dt style={{ color: brand.slate }}>Downtime per failure</dt><dd className="text-right">{num(baseline.hours_per_major_failure, 1)} h</dd>
                <dt style={{ color: brand.slate }}>Minor unplanned h / month</dt><dd className="text-right">{num(baseline.minor_unplanned_hours_per_month)}</dd>
                <dt style={{ color: brand.slate }}>Average PM slippage</dt><dd className="text-right">{num(baseline.pm_slip_days, 1)} d</dd>
                <dt style={{ color: brand.slate }}>Actionable recall (≥24 h lead)</dt><dd className="text-right">{pct(baseline.event_recall, 0)}</dd>
                <dt style={{ color: brand.slate }}>False alarms / truck-week</dt><dd className="text-right">{num(baseline.false_alarms_per_truck_week, 2)}</dd>
              </dl>
            )}
          </Section>
        </div>
        <div className="xl:col-span-8 space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <KpiTile label="Failures avoided / month" value={num(res?.failures_avoided_vs_baseline_per_month, 1)} tone="good" loading={!res} />
            <KpiTile label="Physical availability" value={pct(sc?.physical_availability)} sub={res ? `${res.delta_availability_pts >= 0 ? '+' : ''}${res.delta_availability_pts.toFixed(2)} pts vs today` : undefined} loading={!res}
              tone={res?.meets_target ? 'good' : 'warn'} />
            <KpiTile label="USD impact / year" value={usd(res?.usd_impact_per_year)} tone={res && res.usd_impact_per_year >= 0 ? 'accent' : 'bad'} sub="simulated" loading={!res} />
            <KpiTile label="Gap to target" value={res ? (res.meets_target ? 'met' : `${res.availability_gap_pts.toFixed(2)} pts`) : '—'} tone={res?.meets_target ? 'good' : 'warn'} loading={!res} />
          </div>
          <Section title="Scenario vs today (per month)">
            {res && (
              <Table caption="Scenario comparison" rowKey={(r) => str(r.metric)} rows={[
                { metric: 'Expected major failures', today: num(res.baseline.expected_major_failures_per_month, 1), scen: num(sc?.expected_major_failures_per_month, 1) },
                { metric: 'Converted to planned repairs', today: '0.0', scen: num(sc?.failures_avoided_per_month, 1) },
                { metric: 'PM services', today: num(res.baseline.pm_services_per_month, 0), scen: num(sc?.pm_services_per_month, 0) },
                { metric: 'Unplanned down hours', today: num(res.baseline.unplanned_down_hours_per_month), scen: num(sc?.unplanned_down_hours_per_month) },
                { metric: 'Planned down hours', today: num(res.baseline.planned_down_hours_per_month), scen: num(sc?.planned_down_hours_per_month) },
                { metric: 'Alerts inspected', today: '0', scen: num(sc?.alerts_actioned_per_month, 0) },
                { metric: 'Total downtime + maintenance cost', today: usd(res.baseline.total_cost_per_month_usd), scen: usd(sc?.total_cost_per_month_usd) },
              ]} columns={[{ key: 'metric', header: 'Metric' }, { key: 'today', header: 'Today (OEM 21 d, no model)', align: 'right' }, { key: 'scen', header: 'Scenario', align: 'right' }]} />
            )}
            <SimulatedNote text={`${res?.label ?? ''}. Hazard model and cost assumptions: config/business_assumptions.yml; Python reference implementation: src/ml/whatif.py.`} />
          </Section>
          <Section title="Saved scenarios (Lakebase ops.scenarios)">
            <LoadState loading={!saved} empty={!!saved && !saved.length} emptyText="No saved scenarios yet.">
              <Table caption="Saved scenarios" rows={saved ?? []} rowKey={(r) => str(r.scenario_id)} columns={[
                { key: 'created_at', header: 'Saved', render: (r) => str(r.created_at).slice(0, 16).replace('T', ' ') },
                { key: 'name', header: 'Name' }, { key: 'pm_interval_days', header: 'PM d', align: 'right' },
                { key: 'alert_action_rate', header: 'Actioned', align: 'right', render: (r) => pct(r.alert_action_rate, 0) },
                { key: 'physical_availability', header: 'Availability', align: 'right', render: (r) => pct(r.physical_availability) },
                { key: 'expected_failures_avoided', header: 'Failures avoided/mo', align: 'right', render: (r) => num(r.expected_failures_avoided, 1) },
                { key: 'usd_impact', header: 'USD / yr', align: 'right', render: (r) => usd(r.usd_impact) },
                { key: 'created_by', header: 'By' },
              ]} />
            </LoadState>
          </Section>
        </div>
      </div>
    </div>
  );
}
