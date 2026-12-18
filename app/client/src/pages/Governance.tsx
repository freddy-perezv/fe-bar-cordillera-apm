import { useEffect, useState } from 'react';
import { BarChart, useAnalyticsQuery } from '@databricks/appkit-ui/react';
import { KpiTile, LoadState, PageHeader, Section, Table, str } from '../components/ui';
import { brand, num, pct } from '../theme';

type Rec = Record<string, unknown>;
function catalogLink(host: string, fq: string) {
  const [c, s, t] = fq.split('.');
  return `${host}/explore/data/${c}/${s}/${t}?activeTab=lineage`;
}

export function Governance() {
  const [host, setHost] = useState('');
  useEffect(() => {
    fetch('/api/ops/workspace')
      .then((r) => r.json() as Promise<{ host?: string }>)
      .then((j) => setHost(j.host ?? ''))
      .catch(() => setHost(''));
  }, []);
  const dq = useAnalyticsQuery('dq_expectations', {});
  const checks = useAnalyticsQuery('data_health_checks', {});
  const psi = useAnalyticsQuery('psi_drift', {});
  const lin = useAnalyticsQuery('lineage_edges', {});
  const cost = useAnalyticsQuery('governance_cost', {});
  const model = useAnalyticsQuery('model_summary', {});

  const dqRows = (dq.data ?? []) as Rec[];
  const passed = dqRows.reduce((a, r) => a + Number(r.passed_records ?? 0), 0);
  const failed = dqRows.reduce((a, r) => a + Number(r.failed_records ?? 0), 0);
  const chk = (checks.data ?? []) as Rec[];
  const chkPass = chk.filter((r) => r.pass === true || r.pass === 'true').length;
  const costRows = (cost.data ?? []) as Rec[];
  const tax = costRows.find((r) => r.category === 'GOVERNANCE_TAX') ?? costRows.find((r) => r.category === 'GOVERNANCE_TAX_PROXY');
  const lastPsi = ((psi.data ?? []) as Rec[]).slice(-1)[0];
  const m = (model.data ?? [])[0] as Rec | undefined;

  return (
    <div className="space-y-4">
      <PageHeader title="Governance & Data Health" subtitle="Unity Catalog lineage, named data-quality expectations, freshness SLAs, model drift (PSI) and the cost of governance itself." />
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        <KpiTile label="Expectation pass rate" value={pct(passed / Math.max(passed + failed, 1), 2)} sub={`${num(failed)} rows quarantined/flagged`} loading={dq.loading} tone="good" />
        <KpiTile label="SLA checks passing" value={`${chkPass} / ${chk.length}`} loading={checks.loading} tone={chkPass === chk.length ? 'good' : 'warn'} />
        <KpiTile label="Risk-score PSI (last month)" value={lastPsi ? Number(lastPsi.psi_risk_score).toFixed(3) : '—'} sub={lastPsi ? str(lastPsi.status).replace('_', ' ') : ''} loading={psi.loading}
          tone={lastPsi && Number(lastPsi.psi_risk_score) >= 0.25 ? 'bad' : lastPsi && Number(lastPsi.psi_risk_score) >= 0.1 ? 'warn' : 'good'} />
        <KpiTile label="Governance tax" value={tax ? pct(tax.share_of_total, 1) : '—'} sub={tax ? str(tax.category).includes('PROXY') ? 'run-time proxy' : 'from system.billing.usage' : ''} loading={cost.loading} tone="accent" />
        <KpiTile label="Model PR-AUC (test)" value={m ? Number(m.test_pr_auc).toFixed(3) : '—'} sub={m ? `champion v${str(m.champion_version)}` : ''} loading={model.loading} />
        <KpiTile label="False alarms / truck-week" value={m ? Number(m.false_alarm_rate_per_truck_week).toFixed(2) : '—'} sub={m ? `median lead ${num(m.median_lead_time_hours)} h` : ''} loading={model.loading} />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Section title="Named expectations (pl_apm_medallion)" note="From the Spark Declarative Pipeline event log. expect_or_drop rows are kept in silver.telemetry_quarantine with the failed rule names.">
          <LoadState loading={dq.loading} error={dq.error} empty={!dqRows.length}>
            <Table caption="Expectation results" rows={dqRows} rowKey={(r) => `${str(r.dataset)}.${str(r.expectation)}`} columns={[
              { key: 'dataset', header: 'Dataset', render: (r) => str(r.dataset).split('.').slice(-1)[0] },
              { key: 'expectation', header: 'Expectation' },
              { key: 'passed_records', header: 'Passed', align: 'right', render: (r) => num(r.passed_records) },
              { key: 'failed_records', header: 'Failed', align: 'right', render: (r) => num(r.failed_records) },
              { key: 'failure_rate', header: 'Fail %', align: 'right', render: (r) => pct(r.failure_rate, 3) },
            ]} />
          </LoadState>
        </Section>
        <Section title="Freshness, volume & integrity SLAs">
          <LoadState loading={checks.loading} error={checks.error} empty={!chk.length}>
            <Table caption="Data health checks" rows={chk} rowKey={(r) => str(r.check_name)} columns={[
              { key: 'check_name', header: 'Check' }, { key: 'value', header: 'Value' }, { key: 'rule', header: 'Rule' },
              { key: 'pass', header: 'Status', render: (r) => (r.pass === true || r.pass === 'true'
                ? <span style={{ color: brand.success }} className="font-semibold">PASS</span>
                : <span style={{ color: brand.critical }} className="font-semibold">FAIL</span>) },
            ]} />
          </LoadState>
        </Section>
        <Section title="Model drift — monthly PSI of the risk score" note="PSI < 0.10 stable · 0.10–0.25 moderate · ≥ 0.25 significant (triggers retraining review).">
          <LoadState loading={psi.loading} error={psi.error} empty={!psi.data?.length}>
            <BarChart data={((psi.data ?? []) as Rec[]).map((r) => ({ month: str(r.month), psi: Number(r.psi_risk_score) }))} xKey="month" yKey="psi" height={220} colors={[brand.navy]} ariaLabel="Monthly PSI of risk score" />
          </LoadState>
        </Section>
        <Section title="Governance tax (compute share)" note="Governance = governance job (tags, grants, monitors, lineage) + DQ monitoring + quality gate + quarantine flow; see docs/governance.md.">
          <LoadState loading={cost.loading} error={cost.error} empty={!costRows.length} emptyText="Cost report not computed yet (billing data lags a few hours).">
            <Table caption="Governance cost report" rows={costRows} rowKey={(r) => str(r.category)} columns={[
              { key: 'category', header: 'Category' },
              { key: 'dbus', header: 'DBUs', align: 'right', render: (r) => (r.dbus == null ? '—' : num(r.dbus, 2)) },
              { key: 'share_of_total', header: 'Share', align: 'right', render: (r) => pct(r.share_of_total, 1) },
              { key: 'method', header: 'Method' },
            ]} />
          </LoadState>
        </Section>
      </div>
      <Section title="Unity Catalog lineage (table level)" note="Snapshot of system.access.table_lineage for this catalog. Open a table in Catalog Explorer to see interactive column lineage.">
        <LoadState loading={lin.loading} error={lin.error} empty={!lin.data?.length}>
          <Table caption="Lineage edges" rows={(lin.data ?? []) as Rec[]} rowKey={(r) => `${str(r.source)}>${str(r.target)}`} columns={[
            { key: 'source', header: 'Source', render: (r) => <a className="underline" style={{ color: brand.copperText }} href={catalogLink(host, str(r.source))} target="_blank" rel="noreferrer">{str(r.source).replace('fe_bar_cordillera.', '')}</a> },
            { key: 'target', header: 'Target', render: (r) => <a className="underline" style={{ color: brand.copperText }} href={catalogLink(host, str(r.target))} target="_blank" rel="noreferrer">{str(r.target).replace('fe_bar_cordillera.', '')}</a> },
            { key: 'entity_type', header: 'Produced by' },
          ]} />
        </LoadState>
      </Section>
      <p className="text-xs" style={{ color: brand.slate }}>Row filter: planners see only their assigned pits (ops.pit_row_filter). Column mask: operator_id visible only to planners/engineers (ops.mask_operator_id).</p>
    </div>
  );
}
