// Interactive SVG site map: pit outlines, haul roads, shovels, crushers (silver.pit_geometry GeoJSON) and
// each haul truck's last GNSS position coloured by its current risk band. No external tile server needed.
import { useMemo } from 'react';
import { brand, riskColor } from '../theme';

type Geo = { type: string; coordinates: unknown };
export interface GeometryRow { feature_id: string; feature_type: string; name: string; pit_id: string | null; geometry_json: string }
export interface PositionRow { truck_id: string; pit_id: string; risk_band: string; risk_score: number; lat: number | null; lon: number | null; current_status: string }

const W = 720;
const H = 420;

export function PitMap({ geometry, positions, onTruck }: { geometry: GeometryRow[]; positions: PositionRow[]; onTruck: (id: string) => void }) {
  const { feats, project } = useMemo(() => {
    const feats = geometry.map((g) => ({ ...g, geo: JSON.parse(g.geometry_json) as Geo }));
    const pts: [number, number][] = [];
    const collect = (c: unknown) => {
      if (Array.isArray(c) && typeof c[0] === 'number') pts.push(c as [number, number]);
      else if (Array.isArray(c)) c.forEach(collect);
    };
    feats.forEach((f) => collect(f.geo.coordinates));
    positions.forEach((p) => p.lon != null && p.lat != null && pts.push([p.lon, p.lat]));
    const xs = pts.map((p) => p[0]);
    const ys = pts.map((p) => p[1]);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const pad = 24;
    const sx = (W - 2 * pad) / (x1 - x0 || 1);
    const sy = (H - 2 * pad) / (y1 - y0 || 1);
    const s = Math.min(sx, sy);
    const project = (lon: number, lat: number): [number, number] => [pad + (lon - x0) * s, H - pad - (lat - y0) * s];
    return { feats, project };
  }, [geometry, positions]);

  const path = (coords: [number, number][]) => coords.map((c, i) => `${i ? 'L' : 'M'}${project(c[0], c[1]).join(',')}`).join(' ');

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto rounded-md" style={{ background: '#F7FAFB' }} role="img"
      aria-label="Site map of Pit Norte, Pit Sur and Pit Este with haul trucks coloured by failure risk">
      {feats.filter((f) => f.feature_type === 'pit').map((f) => {
        const ring = (f.geo.coordinates as [number, number][][])[0];
        const cx = ring.reduce((a, p) => a + p[0], 0) / ring.length;
        const cy = ring.reduce((a, p) => a + p[1], 0) / ring.length;
        const c = project(cx, cy);
        return (
          <g key={f.feature_id}>
            <path d={`${path(ring)} Z`} fill="#DCE7EC" stroke={brand.navy} strokeWidth={1.5} />
            <text x={c[0]} y={c[1] - 40} textAnchor="middle" fontSize={13} fontWeight={600} fill={brand.navy}>{f.name}</text>
          </g>
        );
      })}
      {feats.filter((f) => f.feature_type === 'haul_road').map((f) => (
        <path key={f.feature_id} d={path(f.geo.coordinates as [number, number][])} fill="none" stroke={brand.slate} strokeWidth={3} strokeDasharray="6 4" opacity={0.6} />
      ))}
      {feats.filter((f) => f.feature_type === 'crusher' || f.feature_type === 'shovel').map((f) => {
        const [x, y] = project(...(f.geo.coordinates as [number, number]));
        return f.feature_type === 'crusher' ? (
          <g key={f.feature_id}>
            <rect x={x - 8} y={y - 8} width={16} height={16} fill={brand.copper} />
            <text x={x + 12} y={y + 4} fontSize={11} fill={brand.navy}>{f.feature_id}</text>
          </g>
        ) : (
          <g key={f.feature_id}>
            <polygon points={`${x},${y - 8} ${x + 8},${y + 6} ${x - 8},${y + 6}`} fill={brand.navy} />
            <text x={x + 10} y={y + 4} fontSize={10} fill={brand.slate}>{f.feature_id}</text>
          </g>
        );
      })}
      {positions.filter((p) => p.lat != null && p.lon != null).sort((a, b) => a.risk_score - b.risk_score).map((p) => {
        const [x, y] = project(p.lon as number, p.lat as number);
        const c = riskColor[p.risk_band] ?? brand.slate;
        const r = p.risk_band === 'high' ? 8 : p.risk_band === 'medium' ? 6 : 4.5;
        return (
          <g key={p.truck_id} role="button" tabIndex={0} aria-label={`Truck ${p.truck_id}, ${p.risk_band} risk ${(p.risk_score * 100).toFixed(0)} percent, ${p.current_status}`}
            onClick={() => onTruck(p.truck_id)} onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onTruck(p.truck_id)} style={{ cursor: 'pointer' }}>
            <circle cx={x} cy={y} r={r} fill={c} stroke="#fff" strokeWidth={1.5} />
            {p.risk_band === 'high' && <text x={x + 10} y={y - 8} fontSize={11} fontWeight={700} fill={brand.critical}>{p.truck_id}</text>}
          </g>
        );
      })}
      <g transform={`translate(${W - 170}, ${H - 70})`} fontSize={11} fill={brand.navy}>
        <rect width={160} height={60} rx={6} fill="#fff" opacity={0.92} stroke="#C9D8E0" />
        {(['high', 'medium', 'low'] as const).map((b, i) => (
          <g key={b} transform={`translate(10, ${14 + i * 15})`}>
            <circle r={5} cx={5} cy={0} fill={riskColor[b]} />
            <text x={16} y={4}>{b} risk</text>
          </g>
        ))}
        <rect x={90} y={8} width={10} height={10} fill={brand.copper} />
        <text x={104} y={17}>crusher</text>
        <polygon points="95,28 101,38 89,38" fill={brand.navy} />
        <text x={104} y={37}>shovel</text>
      </g>
    </svg>
  );
}
