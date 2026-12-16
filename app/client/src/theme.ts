// Cordillera Minerals brand tokens (fictional customer). Mirrors docs/brand/README.md and the deck palette.
// Contrast (WCAG 2.1, verified in tests/test_brand_contrast.py):
//   navy on white 14.8:1 · slate on white 5.8:1 (both also >= 4.5:1 on glacier, see docs/brand/README.md)
//   copper on white 3.8:1 -> copper is used for accents, icons and large text only;
//   copperText (#8C5523, 6.1:1 on white) is used where copper-coloured body text is needed.
export const brand = {
  navy: '#0F2A3D', // Andes Navy - primary
  copper: '#B87333', // accent (non-text / large text)
  copperText: '#8C5523', // accessible copper for small text
  glacier: '#E8F1F5', // background
  slate: '#5B6770', // secondary text
  success: '#2E7D5B',
  warning: '#C98A1B',
  critical: '#B03A2E',
  white: '#FFFFFF',
} as const;

export const riskColor: Record<string, string> = {
  high: brand.critical,
  medium: brand.warning,
  low: brand.success,
};

// categorical series palette for charts (pits)
export const pitColor: Record<string, string> = {
  PIT_NORTE: brand.navy,
  PIT_SUR: brand.copper,
  PIT_ESTE: '#3F7F9A',
};

export const spacing = { unit: 8, pageMargin: 24, gutter: 16 } as const;

export const usd = (v: unknown, digits = 0) =>
  v === null || v === undefined || Number.isNaN(Number(v))
    ? '—'
    : Number(v).toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: digits });
export const pct = (v: unknown, digits = 1) =>
  v === null || v === undefined || Number.isNaN(Number(v)) ? '—' : `${(Number(v) * 100).toFixed(digits)}%`;
export const num = (v: unknown, digits = 0) =>
  v === null || v === undefined || Number.isNaN(Number(v))
    ? '—'
    : Number(v).toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits });

export const SIMULATED = 'simulated, to be validated in pilot with customer baseline';
