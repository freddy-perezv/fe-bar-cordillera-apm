import { Button, Input, Label, Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@databricks/appkit-ui/react';
import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { api, str, LoadState, PageHeader, RiskBadge, Section, SimulatedNote, Table } from '../components/ui';
import { brand, num, pct, usd } from '../theme';

type Rec = Record<string, unknown>;

export function WorkOrders() {
  const nav = useNavigate();
  const [pit, setPit] = useState('ALL');
  const [band, setBand] = useState('ALL');
  const [minUsd, setMinUsd] = useState('0');
  const [queue, setQueue] = useState<Rec[] | null>(null);
  const [audit, setAudit] = useState<Rec[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    setErr(null);
    const q = new URLSearchParams({ pit, band, minUsd: str(Number(minUsd) || 0) });
    Promise.all([api<Rec[]>(`/api/ops/queue?${q}`), api<Rec[]>('/api/ops/actions?limit=50')])
      .then(([a, b]) => { setQueue(a); setAudit(b); })
      .catch((e: Error) => setErr(e.message));
  }, [pit, band, minUsd]);
  useEffect(load, [load]);

  async function quick(r: Rec, decision: 'approve' | 'defer') {
    setBusy(str(r.truck_id));
    try {
      await api('/api/ops/actions', { method: 'POST', body: JSON.stringify({
        truck_id: r.truck_id, decision, reason_code: decision === 'approve' ? 'RISK_CONFIRMED' : 'PRODUCTION_PRIORITY',
        score_date: str(r.score_date).slice(0, 10), risk_score: Number(r.risk_score),
        usd_avoided_estimate: Number(r.usd_avoided_if_actioned), model_version: str(r.model_version) }) });
      load();
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Work Orders" subtitle="Risk-ranked maintenance queue served from Lakebase (synced gold tables) with one-click planner decisions and a full audit trail." />
      <Section title="Filters">
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-4 items-end">
          <div>
            <Label htmlFor="f-pit">Pit</Label>
            <Select value={pit} onValueChange={setPit}><SelectTrigger id="f-pit"><SelectValue /></SelectTrigger>
              <SelectContent>{['ALL', 'PIT_NORTE', 'PIT_SUR', 'PIT_ESTE'].map((x) => <SelectItem key={x} value={x}>{x === 'ALL' ? 'All pits' : x}</SelectItem>)}</SelectContent></Select>
          </div>
          <div>
            <Label htmlFor="f-band">Priority (risk band)</Label>
            <Select value={band} onValueChange={setBand}><SelectTrigger id="f-band"><SelectValue /></SelectTrigger>
              <SelectContent>{['ALL', 'high', 'medium', 'low'].map((x) => <SelectItem key={x} value={x}>{x === 'ALL' ? 'All bands' : x}</SelectItem>)}</SelectContent></Select>
          </div>
          <div>
            <Label htmlFor="f-usd">Min USD avoided</Label>
            <Input id="f-usd" type="number" min={0} step={500} value={minUsd} onChange={(e) => setMinUsd(e.target.value)} />
          </div>
          <Button variant="outline" onClick={load}>Refresh</Button>
        </div>
      </Section>
      <Section title={`Maintenance queue (${queue?.length ?? 0} trucks)`} note="Approve = schedule a planned repair; defer = keep running with a recorded justification. Every decision is attributed to the signed-in user.">
        <LoadState loading={!queue && !err} error={err} empty={!!queue && !queue.length}>
          <Table caption="Maintenance queue" rows={queue ?? []} rowKey={(r) => str(r.truck_id)} onRowClick={(r) => void nav(`/truck/${str(r.truck_id)}`)} columns={[
            { key: 'priority_rank', header: '#', align: 'right' },
            { key: 'truck_id', header: 'Truck', render: (r) => <span className="font-semibold">{str(r.truck_id)}</span> },
            { key: 'pit_id', header: 'Pit' },
            { key: 'risk_band', header: 'Band', render: (r) => <RiskBadge band={str(r.risk_band)} /> },
            { key: 'risk_score', header: 'P(fail)', align: 'right', render: (r) => pct(r.risk_score, 0) },
            { key: 'usd_avoided_if_actioned', header: 'USD avoided', align: 'right', render: (r) => usd(r.usd_avoided_if_actioned) },
            { key: 'current_status', header: 'Status', render: (r) => str(r.current_status ?? '').replace('_', ' ') },
            { key: 'pm_overdue_days', header: 'PM overdue (d)', align: 'right', render: (r) => num(r.pm_overdue_days, 1) },
            { key: 'last_decision', header: 'Last decision', render: (r) => r.last_decision ? `${str(r.last_decision)} · ${str(r.last_reason)}` : '—' },
            { key: 'actions', header: 'Decide', render: (r) => (
              <div className="flex gap-1" onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
                <Button size="sm" disabled={busy === r.truck_id} onClick={() => void quick(r, 'approve')} aria-label={`Approve planned repair for ${str(r.truck_id)}`}>Approve</Button>
                <Button size="sm" variant="outline" disabled={busy === r.truck_id} onClick={() => void quick(r, 'defer')} aria-label={`Defer ${str(r.truck_id)}`}>Defer</Button>
              </div>) },
          ]} />
        </LoadState>
      </Section>
      <Section title="Decision audit trail (latest 50)">
        <LoadState loading={!audit && !err} empty={!!audit && !audit.length} emptyText="No planner decisions yet.">
          <Table caption="Decision audit trail" rows={audit ?? []} rowKey={(r) => str(r.action_id)} columns={[
            { key: 'decided_at', header: 'When (UTC)', render: (r) => str(r.decided_at).slice(0, 19).replace('T', ' ') },
            { key: 'truck_id', header: 'Truck' }, { key: 'pit_id', header: 'Pit' }, { key: 'decision', header: 'Decision' },
            { key: 'reason_code', header: 'Reason' },
            { key: 'risk_score', header: 'Risk at decision', align: 'right', render: (r) => pct(r.risk_score, 0) },
            { key: 'usd_avoided_estimate', header: 'USD est.', align: 'right', render: (r) => usd(r.usd_avoided_estimate) },
            { key: 'model_version', header: 'Model v' }, { key: 'decided_by', header: 'By' },
          ]} />
        </LoadState>
      </Section>
      <p className="text-xs" style={{ color: brand.slate }}>Operator identities are pseudonymised; planner identities come from Databricks Apps SSO headers.</p>
      <SimulatedNote />
    </div>
  );
}
