// Shared UI building blocks: KPI tiles, loading / empty / error states, risk badges, accessible tables.
import { Card, CardContent, CardHeader, CardTitle, Skeleton } from '@databricks/appkit-ui/react';
import type { ReactNode } from 'react';
import { brand, riskColor } from '../theme';

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-2 mb-4">
      <div>
        <h1 className="text-2xl font-bold" style={{ color: brand.navy }}>
          {title}
        </h1>
        {subtitle && (
          <p className="text-sm mt-1" style={{ color: brand.slate }}>
            {subtitle}
          </p>
        )}
      </div>
      {actions}
    </div>
  );
}

export function KpiTile({ label, value, sub, tone, loading }: {
  label: string; value: ReactNode; sub?: ReactNode; tone?: 'good' | 'warn' | 'bad' | 'accent'; loading?: boolean;
}) {
  const bar = tone === 'good' ? brand.success : tone === 'warn' ? brand.warning : tone === 'bad' ? brand.critical : tone === 'accent' ? brand.copper : brand.navy;
  return (
    <Card className="shadow-sm overflow-hidden" role="group" aria-label={label}>
      <div style={{ height: 4, background: bar }} />
      <CardContent className="pt-4 pb-4">
        <div className="text-xs font-medium uppercase tracking-wide" style={{ color: brand.slate }}>
          {label}
        </div>
        {loading ? (
          <Skeleton className="h-8 w-24 mt-2" />
        ) : (
          <div className="text-2xl font-bold mt-1" style={{ color: brand.navy }}>
            {value}
          </div>
        )}
        {sub && (
          <div className="text-xs mt-1" style={{ color: brand.slate }}>
            {sub}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function Section({ title, children, right, note }: { title: string; children: ReactNode; right?: ReactNode; note?: string }) {
  return (
    <Card className="shadow-sm">
      <CardHeader className="pb-2 flex flex-row items-center justify-between gap-2">
        <CardTitle className="text-base" style={{ color: brand.navy }}>
          {title}
        </CardTitle>
        {right}
      </CardHeader>
      <CardContent>
        {children}
        {note && (
          <p className="text-xs mt-3" style={{ color: brand.slate }}>
            {note}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

export function LoadState({ loading, error, empty, emptyText, children, rows = 4 }: {
  loading: boolean; error?: string | null; empty?: boolean; emptyText?: string; children: ReactNode; rows?: number;
}) {
  if (loading)
    return (
      <div className="space-y-2" role="status" aria-live="polite" aria-label="Loading">
        {Array.from({ length: rows }, (_, i) => (
          <Skeleton key={i} className="h-5 w-full" />
        ))}
      </div>
    );
  if (error)
    return (
      <div role="alert" className="text-sm p-3 rounded-md" style={{ background: '#F6E1DE', color: brand.critical }}>
        Could not load data: {error}
      </div>
    );
  if (empty)
    return (
      <div className="text-sm p-3 rounded-md" style={{ background: brand.glacier, color: brand.slate }}>
        {emptyText ?? 'No data for the current selection.'}
      </div>
    );
  return <>{children}</>;
}

export function RiskBadge({ band }: { band: string | null | undefined }) {
  const b = (band ?? 'low').toLowerCase();
  const c = riskColor[b] ?? brand.slate;
  return (
    <span
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-semibold"
      style={{ background: `${c}1A`, color: b === 'medium' ? '#7A5410' : c, border: `1px solid ${c}` }}
    >
      <span aria-hidden style={{ width: 8, height: 8, borderRadius: 8, background: c, display: 'inline-block' }} />
      {b}
    </span>
  );
}

export function SimulatedNote({ text }: { text?: string }) {
  return (
    <p className="text-xs italic mt-2" style={{ color: brand.slate }}>
      {text ?? 'USD and impact figures: simulated, to be validated in pilot with customer baseline. Synthetic data, fictional customer.'}
    </p>
  );
}

/** Safe display string for unknown query/API values (objects are JSON-encoded, null -> fallback). */
export function str(v: unknown, fallback = '—'): string {
  if (v === null || v === undefined) return fallback;
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v as string | number | boolean);
}

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => ReactNode;
  align?: 'left' | 'right';
}

export function Table<T extends Record<string, unknown>>({ rows, columns, caption, onRowClick, rowKey }: {
  rows: T[]; columns: Column<T>[]; caption: string; onRowClick?: (r: T) => void; rowKey: (r: T) => string;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr style={{ borderBottom: `1px solid ${brand.slate}40` }}>
            {columns.map((c) => (
              <th key={c.key} scope="col" className={`py-2 px-2 font-semibold ${c.align === 'right' ? 'text-right' : 'text-left'}`} style={{ color: brand.slate }}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={rowKey(r)}
              className={onRowClick ? 'cursor-pointer hover:bg-[#F3E6DA] focus:bg-[#F3E6DA]' : ''}
              style={{ borderBottom: '1px solid #E1EAEF' }}
              tabIndex={onRowClick ? 0 : undefined}
              onClick={onRowClick ? () => onRowClick(r) : undefined}
              onKeyDown={onRowClick ? (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onRowClick(r); } } : undefined}
            >
              {columns.map((c) => (
                <td key={c.key} className={`py-2 px-2 ${c.align === 'right' ? 'text-right tabular-nums' : ''}`}>
                  {c.render ? c.render(r) : str(r[c.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...init });
  if (!res.ok) {
    let detail = '';
    try {
      const b = (await res.json()) as { error?: string; detail?: string };
      detail = [b.error, b.detail].filter(Boolean).join(': ');
    } catch {
      /* ignore */
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}
