# UI_DESIGN_SYSTEM.md — STUDYFORGE AI

## 1. Design Philosophy
STUDYFORGE AI blends a calm, distraction-free educational SaaS aesthetic inspired by CourseIt's structured clarity (floating pill header, generous whitespace, hairline borders, interactive feature showcases, clean lesson syllabus & Video/Article toggle) with a crisp Indigo/Violet identity designed for deep focus.

### Core Principles
- **Distraction-free learning**: Clean reading widths (`max-w-3xl`), quiet borders, zero visual clutter.
- **No generic admin bloat**: No random KPI widgets or heavy drop shadows; every card reflects real user learning state.
- **Subtle motion**: Smooth 150–250ms transitions, subtle `-1px` hover lift on primary CTAs, `prefers-reduced-motion` support.
- **Accessible by default**: Keyboard-navigable controls, visible focus rings, WCAG AA contrast, semantic HTML.

---

## 2. Color Tokens (CSS Variables)

### Light Theme (`:root`)
| Token | Hex / Value | Usage |
| :--- | :--- | :--- |
| `--bg` | `#FAFAFA` | Page background |
| `--surface` | `#FFFFFF` | Cards, panels, modals, navbar surface |
| `--surface-muted` | `#F4F4F5` | Subtle containers, table headers, input fills |
| `--text-primary` | `#171717` | Headings, primary body copy |
| `--text-secondary` | `#737373` | Captions, metadata, helper text |
| `--border` | `#E5E7EB` | 1px hairline borders and dividers |
| `--accent` | `#6366F1` | Primary brand Indigo (CTAs, active states) |
| `--accent-hover` | `#4F46E5` | Primary button hover |
| `--accent-soft` | `#EEF2FF` | Pill badges, active sidebar highlights |
| `--accent-secondary` | `#8B5CF6` | Secondary Violet accent (AI badges, highlights) |
| `--success-bg` / `--success-fg` | `#ECFDF5` / `#059669` | Completed lessons, passing scores |
| `--warning-bg` / `--warning-fg` | `#FFFBEB` / `#D97706` | Due reviews, partial progress |
| `--error-bg` / `--error-fg` | `#FEF2F2` / `#DC2626` | Validation errors, failed builds |

### Dark Theme (`.dark`)
| Token | Hex / Value | Usage |
| :--- | :--- | :--- |
| `--bg` | `#111827` | Deep slate dark background |
| `--surface` | `#1F2937` | Elevated cards, sidebar, modals |
| `--surface-muted` | `#182230` | Muted panels, skeleton bases |
| `--text-primary` | `#F9FAFB` | Headings, primary text |
| `--text-secondary` | `#9CA3AF` | Secondary text, timestamps |
| `--border` | `#374151` | Subtle dark borders |
| `--accent` | `#818CF8` | High-contrast Indigo accent in dark mode |
| `--accent-hover` | `#6366F1` | Hover state |
| `--accent-soft` | `#1E1B4B` | Soft Indigo pill background |
| `--accent-secondary` | `#A78BFA` | Secondary Violet accent |
| `--success-bg` / `--success-fg` | `#064E3B` / `#6EE7B7` | Dark mode success |
| `--warning-bg` / `--warning-fg` | `#451A03` / `#FCD34D` | Dark mode warning |
| `--error-bg` / `--error-fg` | `#450A0A` / `#FCA5A5` | Dark mode error |

---

## 3. Typography
- **Primary UI & Body Font**: `Inter` (`next/font/google`), fallback `system-ui, sans-serif`.
- **Display / Headings**: `Inter` with tight tracking (`-0.025em`) and optional italic Indigo emphasis on hero/section hooks.
- **Monospace**: `JetBrains Mono` for video timestamps (`02:45`), URL previews, durations, and code blocks.

### Type Scale
- **Hero H1**: `clamp(2.25rem, 4.8vw, 3.75rem)`, `font-weight: 700`, `line-height: 1.08`
- **Section H2**: `clamp(1.75rem, 3.2vw, 2.5rem)`, `font-weight: 700`, `line-height: 1.15`
- **Page / Card H3**: `1.25rem`, `font-weight: 600`, `line-height: 1.3`
- **Body**: `0.95rem–1rem`, `line-height: 1.65`, `max-width: 68ch`
- **Label / Pill**: `0.75rem`, `font-weight: 500`, `letter-spacing: 0.02em`

---

## 4. Layout, Shape & Components

### Radii & Borders
- **Cards & Showcases**: `16px` (`rounded-2xl`) with `1px solid var(--border)` and minimal/no heavy drop shadow.
- **Buttons, Pills, Search Inputs**: `9999px` (`rounded-full`) on marketing CTAs and filter chips; `10px` (`rounded-xl`) on dense dashboard form inputs.

### Navigation Patterns
- **Public Navbar**: Floating centered pill (`backdrop-blur-md bg-[var(--surface)]/85 border border-[var(--border)] rounded-full`) with StudyForge AI mark, links (`Features`, `How it works`, `Courses`, `Pricing`, `FAQ`), Theme Switch, and `Start Learning` CTA.
- **Authenticated Shell**: Fixed left sidebar (`256px` desktop, collapsible drawer on mobile) + sticky top bar (`64px`) with breadcrumb/page title, quick-create CTA, notifications popover, theme toggle, and user menu.

### Key Component Patterns
- **Interactive Feature Showcases**: Centered stacked showcases on the landing page with interactive client previews (Placement reduction slider/checklist, Video/Article switcher, Quiz moment replay, Daily pace 30/60/90/120 toggle, Roadmap stage chain, Clickable timestamp notes).
- **Empty States**: Clean icon badge, concise explanation of why the area is empty, and a single primary CTA (e.g., *"Create your first AI course"*).
- **Loading & Error States**: Pulse skeleton placeholders matching card layouts, inline form error text, retry buttons on failed fetches, and Sonner toast feedback.
