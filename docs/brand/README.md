# Brand - Cordillera Minerals (fictional)

Brand tokens for the synthetic customer. They are used by the App (`app/client/src/theme.ts`, `app/client/src/index.css`) and by the logo files in this folder. Nothing here is a real company's identity.

## 1. Palette

| Token | Name | Hex | Role |
|---|---|---|---|
| `navy` | Andes Navy | `#0F2A3D` | Primary: header, headings, primary buttons, body text |
| `glacier` | Glacier | `#E8F1F5` | Page background |
| `slate` | Slate | `#5B6770` | Secondary text, captions, footers |
| `copper` | Copper | `#B87333` | **Accent only**: highlight marks, focus ring, chart series, logo accent |
| `copperText` | Copper text | `#8C5523` | The only copper-family colour allowed for small or body text |
| `success` | Success | `#2E7D5B` | Low-risk band, positive status |
| `warning` | Warning | `#C98A1B` | Medium-risk band (use with navy text, not white) |
| `critical` | Critical | `#B03A2E` | High-risk band, errors, destructive actions |
| `white` | White | `#FFFFFF` | Cards, text on navy |
| Series 3 | Mountain blue | `#3F7F9A` | Third categorical series (PIT_ESTE) |

Supporting tints used in the App: `#DBE7ED` (secondary, muted), `#C9D8E0` (borders and inputs), `#F3E6DA` (copper tint for accent backgrounds).

## 2. Contrast (WCAG 2.x relative-luminance formula)

Ratios recomputed for this document. The comments in `app/client/src/theme.ts` quote slightly different values (for example navy on white 14.6:1, copper on white 3.4:1, copperText 5.9:1). Those comments should be updated to the values below; the test in `tests/test_rag_and_brand.py` only checks the 4.5:1 minimum and that copper on white is below 4.5:1.

| Foreground on background | Ratio | Passes WCAG AA text (4.5:1)? |
|---|---|---|
| Navy on white | **14.8 : 1** | Yes |
| Navy on glacier | **12.9 : 1** | Yes |
| White on navy | **14.8 : 1** | Yes |
| Slate on white | **5.8 : 1** | Yes |
| Slate on glacier | **5.1 : 1** | Yes |
| Copper text (`#8C5523`) on white | **6.1 : 1** | Yes |
| Copper text on glacier | **5.3 : 1** | Yes |
| Copper (`#B87333`) on white | **3.8 : 1** | **No** - accent, non-text or large text only |
| Copper on navy | 3.9 : 1 | No - non-text only |
| Success on white | 5.0 : 1 | Yes |
| Critical on white | 6.0 : 1 | Yes |
| Warning on white | 2.9 : 1 | **No** - do not use white text on warning |
| Warning on navy | 5.0 : 1 | Yes - use navy text on warning instead of white |
| Mountain blue on white | 4.5 : 1 | Borderline (4.46) - use for graphics, not small text |

## 3. Typography

- **Font:** Inter (variable), loaded via `@fontsource-variable/inter` in the App. Fallbacks: `Inter`, `Segoe UI`, `system-ui`, `sans-serif`.
- **Numbers:** tabular figures for KPI tiles and tables (`font-feature-settings: "tnum" 1`).
- **Logo wordmark:** Inter 700 for "Cordillera", Inter 500 with letter-spacing for "MINERALS" (as set in `cm_wordmark.svg`).
- No type-scale spec exists in the repo; sizes are set per component in the App.

## 4. Logo usage

| File | Use | Notes |
|---|---|---|
| `cm_logo.svg` | Monogram (square): app header, favicon source, avatars | 96 x 96; navy tile with ridge line and copper peak; "CM" wordmark in white with copper M |
| `cm_wordmark.svg` | Horizontal lockup with name: title slides, documents | 420 x 96; monogram + "Cordillera" (navy) and "MINERALS" (copper, spaced) |

Proposed usage rules (this project's own rules, not from a formal brand guide):
1. Leave clear space around the logo; the simplest proxy is the height of the monogram "C".
2. Do not recolour the monogram tile.
3. Keep the wordmark large enough that the "MINERALS" tracking stays legible; set a minimum width when a brand guide exists.
4. The logo marks a **fictional** company. Keep the disclaimer ("fictional company, synthetic data") on every external page; the App footer does this.

## 5. Copper rule

- Copper `#B87333` is an **accent colour**: rules, highlights, focus rings, series markers and the monogram peak.
- It is **not** used for body text or small labels. For copper-coloured small text use `#8C5523` (copperText).
- In charts, copper is one series colour among navy, mountain blue, success and warning. Do not use copper as the only way to show a status.

## 6. Risk colours

| Band | Colour | Label always shown |
|---|---|---|
| High | Critical `#B03A2E` | Text "High" |
| Medium | Warning `#C98A1B` | Text "Medium" (navy text) |
| Low | Success `#2E7D5B` | Text "Low" |

Colour is never the only signal; every band has a text label and an icon or position.

## 7. Where the tokens live

- `app/client/src/theme.ts` - `brand` object, risk and pit colour maps, formatting helpers (`usd`, `pct`, `num`), `SIMULATED` label string.
- `app/client/src/index.css` - CSS variables (Glacier background, Andes Navy foreground, copper focus ring).
- `docs/brand/cm_logo.svg`, `docs/brand/cm_wordmark.svg` - logos.
