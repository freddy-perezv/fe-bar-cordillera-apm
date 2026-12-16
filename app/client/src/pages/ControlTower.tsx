import { LineChart, Select, SelectContent, SelectItem, SelectTrigger, SelectValue, Label } from '@databricks/appkit-ui/react';
import { useAnalyticsQuery } from '@databricks/appkit-ui/react';
import { sql } from '@databricks/appkit-ui/js';
import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router';
import { KpiTile, LoadState, PageHeader, RiskBadge, Section, SimulatedNote, Table, str } from '../components/ui';
import { PitMap, type GeometryRow, type PositionRow } from '../components/PitMap';
import { brand, num, pct, pitColor, usd } from '../theme';

const PITS = ['ALL', 'PIT_NORTE', 'PIT_SUR', 'PIT_ESTE'];

type Row = Record<string, unknown>;
const toGeometry = (rows: readonly Row[] | null): GeometryRow[] =>
  (rows ?? []).map((r) => ({ feature_id: str(r.feature_id), feature_type: str(r.feature_type), name: str(r.name, ''),
    pit_id: r.pit_id == null ? null : str(r.pit_id), geometry_json: str(r.geometry_json, '{}') }));
const toPositions = (rows: readonly Row[] | null): PositionRow[] =>
  (rows ?? []).map((r) => ({ truck_id: str(r.truck_id), pit_id: str(r.pit_id), risk_band: str(r.risk_band, 'low'),
    risk_score: Number(r.risk_score ?? 0), lat: r.lat == null ? null : Number(r.lat), lon: r.lon == null ? null : Number(r.lon),
    current_status: str(r.current_status, '') }));

export function ControlTower() {
  const nav = useNavigate();
  const [pit, setPit] = useState('ALL');
  const fleet = useAnalyticsQuery('kpi_fleet_30d', {});
  const cost = useAnalyticsQuery('kpi_cost_reliability', {});
  const pm = useAnalyticsQuery('kpi_pm_and_risk', {});
  const trend = useAnalyticsQuery('availability_trend', {});
  const ranking = useAnalyticsQuery('risk_ranking', { pit: sql.string(pit) });
  const geo = useAnalyticsQuery('pit_geometry', {});
  const pos = useAnalyticsQuery('truck_positions', {});

  const f = fleet.data?.[0];
  const c = cost.data?.[0];
  const p = pm.data?.[0];

  // pivot weekly availability: one column per pit
  const trendData = useMemo(() => {
    const byWeek = new Map<string, Record<string, unknown>>();
    for (const r of trend.data ?? []) {
      const wk = str(r.week).slice(0, 10);
      const row = byWeek.get(wk) ?? { week: wk };
      row[str(r.pit)] = Number(r.availability) * 100;
      byWeek.set(wk, row);
    }
    return [...byWeek.values()].slice(1, -1); // drop partial first/last week
  }, [trend.data]);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Fleet Control Tower"
        subtitle={`Haul-truck availability, cost of downtime and 72-hour failure risk · scores as of ${p?.score_date ?? '…'} · model v${p?.model_version ?? '…'}`}
      />
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-4">
        <KpiTile label="Physical availability (30 d)" value={pct(f?.availability)} loading={fleet.loading} tone={Number(f?.availability) >= 0.92 ? 'good' : 'warn'} sub="target 93.0%" />
        <KpiTile label="Unplanned downtime (30 d)" value={`${num(f?.unplanned_down_hours)} h`} loading={fleet.loading} tone="bad" />
        <KpiTile label="Cost of unplanned downtime (last month)" value={usd(c?.unplanned_downtime_cost_usd)} loading={cost.loading} tone="bad" sub="simulated" />
        <KpiTile label="MTBF (30 d)" value={`${num(f?.mtbf_hours)} h`} loading={fleet.loading} sub="operating h / major failure" />
        <KpiTile label="MTTR (last month)" value={`${num(c?.mttr_hours, 1)} h`} loading={cost.loading} />
        <KpiTile label="PM compliance (8 wk)" value={pct(p?.pm_compliance)} loading={pm.loading} tone={Number(p?.pm_compliance) >= 0.85 ? 'good' : 'warn'} />
        <KpiTile label="High-risk alerts today" value={num(p?.alerts_today)} loading={pm.loading} tone="accent" sub={`${num(p?.watchlist_today)} on watch list`} />
        <KpiTile label="USD avoidable today" value={usd(p?.usd_avoidable_today)} loading={pm.loading} tone="accent" sub="if alerts are actioned (simulated)" />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-7">
          <Section
            title="Prescriptive risk ranking — act in this order"
            right={
              <div className="flex items-center gap-2">
                <Label htmlFor="pit-filter" className="text-xs" style={{ color: brand.slate }}>Pit</Label>
                <Select value={pit} onValueChange={setPit}>
                  <SelectTrigger id="pit-filter" className="w-36 h-8"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {PITS.map((x) => <SelectItem key={x} value={x}>{x === 'ALL' ? 'All pits' : x}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            }
            note="Rank = expected USD avoided if the planner acts now = P(failure ≤72 h) × capture rate × (unplanned − planned repair cost) − inspection cost. Click a truck for drivers and decision."
          >
            <LoadState loading={ranking.loading} error={ranking.error} empty={!ranking.data?.length}>
              <Table
                caption="Trucks ranked by USD avoided if actioned"
                rows={(ranking.data ?? []) as Record<string, unknown>[]}
                rowKey={(r) => str(r.truck_id)}
                onRowClick={(r) => void nav(`/truck/${str(r.truck_id)}`)}
                columns={[
                  { key: 'priority_rank', header: '#', align: 'right' },
                  { key: 'truck_id', header: 'Truck', render: (r) => <span className="font-semibold">{str(r.truck_id)}</span> },
                  { key: 'pit_id', header: 'Pit' },
                  { key: 'risk_score', header: 'P(fail 72 h)', align: 'right', render: (r) => pct(r.risk_score, 0) },
                  { key: 'risk_band', header: 'Band', render: (r) => <RiskBadge band={str(r.risk_band)} /> },
                  { key: 'likely_failure_mode', header: 'Likely mode', render: (r) => str(r.likely_failure_mode ?? '—').replace('_', ' ') },
                  { key: 'usd_avoided_if_actioned', header: 'USD avoided', align: 'right', render: (r) => usd(r.usd_avoided_if_actioned) },
                  { key: 'recommended_action', header: 'Action' },
                ]}
              />
            </LoadState>
          </Section>
        </div>
        <div className="xl:col-span-5">
          <Section title="Site map — trucks by current risk" note="Last reported GNSS position. Click or press Enter on a truck to open its detail.">
            <LoadState loading={geo.loading || pos.loading} error={geo.error || pos.error} empty={!geo.data?.length}>
              <PitMap geometry={toGeometry(geo.data)} positions={toPositions(pos.data)} onTruck={(id) => void nav(`/truck/${id}`)} />
            </LoadState>
          </Section>
        </div>
      </div>

      <Section title="Weekly physical availability by pit (%)" note="Source: governed metric view gold.apm_fleet_availability — the same definition used by the AI/BI dashboard and the Genie Agent.">
        <LoadState loading={trend.loading} error={trend.error} empty={!trendData.length}>
          <LineChart data={trendData} xKey="week" yKey={['PIT_NORTE', 'PIT_SUR', 'PIT_ESTE']} height={260} colors={[pitColor.PIT_NORTE, pitColor.PIT_SUR, pitColor.PIT_ESTE]}
            ariaLabel="Weekly physical availability by pit" valueFormatter={(v) => `${Number(v).toFixed(1)}%`} />
        </LoadState>
      </Section>
      <SimulatedNote />
    </div>
  );
}
