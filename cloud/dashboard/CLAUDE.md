# Frontend & UI Design System Rules - Automatrik Dashboard

You are building a clean, enterprise-grade B2B SaaS invoice management dashboard inspired by Linear, Vercel, and Pinpoint. Prioritize layout structure, information density, accessibility, and zero visual clutter.

## 1. Tech Stack & Component Constraints

- **Framework:** Next.js (App Router) + TypeScript + Tailwind CSS v4
- **Component Library:** Strictly use shadcn/ui components (`Sidebar`, `Button`, `Table`, `Card`, `Badge`, `Dialog`, `Sheet`, `Tabs`, `Select`, `Tooltip`, `Skeleton`, `Sonner`)
- **Icons:** Strictly use Lucide React (`lucide-react`) with consistent `w-4 h-4` sizing inside navigation and buttons, `w-5 h-5` in section headers
- **Visualizations:** Recharts for all analytics via shadcn/ui chart primitives
- **No Custom CSS:** Rely entirely on standard Tailwind CSS utility tokens. Zero `.css` module files or pixel overrides.

## 2. Collapsible Hamburger Sidebar & App Shell

- **Hamburger Toggle:** Include `SidebarTrigger` with `PanelLeft` icon in top-left of sticky header (`h-14 border-b border-zinc-200 bg-white dark:bg-zinc-900`)
- **Expanded State (`w-60`):** Each navigation tab with `w-4 h-4` Lucide icon + clean label text
- **Collapsed State (`w-14` Icon Rail):** Smooth shrink to vertical icon rail with centered icons, `Tooltip` labels on hover
- **Mobile Behavior (`< 768px`):** Click hamburger → slide-over `Sheet` drawer, closes on route selection
- **Main Canvas:** Render pages in `bg-zinc-50 dark:bg-zinc-950` scrollable container (`max-w-7xl mx-auto p-6 space-y-6`)

## 3. Color Palette & Surface Hierarchy

- **Base Surfaces:** Clean neutral zinc
  - Light: `bg-zinc-50` canvas, `bg-white` cards, `border-zinc-200` subtle borders
  - Dark: `bg-zinc-950` canvas, `bg-zinc-900` cards, `border-zinc-800` subtle borders
- **Primary Accent:** High-contrast `zinc-900` text on white buttons, never rainbow gradients
- **Semantic Status Badges ONLY:**
  - Approved: `emerald` (`bg-emerald-500/10 text-emerald-700 border-emerald-200`)
  - Pending: `amber` (`bg-amber-500/10 text-amber-700 border-amber-200`)
  - Failed: `red` (`bg-red-500/10 text-red-700 border-red-200`)
  - Draft: `zinc` (`bg-zinc-500/10 text-zinc-700 border-zinc-200`)

## 4. Enterprise Analytics & KPI Dashboard Style

- **Filter Header:** Breadcrumb title on left, compact `<Select>` filters (`h-8 text-xs`) on right in single toolbar
- **Pure Typography KPI Cards:** White bordered cards (`bg-white border border-zinc-200 rounded-lg p-4`) with:
  1. Small muted label (`text-xs font-medium text-zinc-500`)
  2. Large bold figure (`text-2xl font-semibold text-zinc-900 tabular-nums`)
  3. Zero decorative icons, colored boxes, or graphics
- **2-Color Chart Discipline:** Max two data colors (blue `#0284c7` + amber `#f59e0b`), subtle gridlines, zero 3D effects

## 5. Modal & Alert Header Hygiene

- **No Tinted Icon Boxes:** Never wrap icons in colored squares or circles next to titles
- **Minimal Inline Alerts:** Clean bordered box (`border border-red-200 bg-red-50/50 rounded-md p-4`), no floating badge icons
- **No Duplicate Close Buttons:** Rely on modal's top-right `X` or bottom-right footer action bar

## 6. Data Tables & Human-in-the-Loop

- **Top Search/Filter Toolbar** with clean column alignment
- **Tabular Numbers** (`tabular-nums`) for numeric values
- **Matching `Skeleton` Loading Rows** during fetches
- **Centered Empty State** with muted icon and CTA
- **Right-Side `Sheet` Drawer** for details/approvals, preserving table context

## 7. Copywriting & Anti-Slop Rules

- **No Em Dashes (`—`)** or En Dashes (`–`): Use periods or separate sentences
- **No Country Flags or Decorative Emojis:** No 🌍, ⚡, 🚀, etc.
- **No Marketing Fluff Badges:** No "AI-Powered", "New", "Smart", "Beta", "Pro"
- **Direct Microcopy:** `"Save Changes"`, `"Approve Publication"`, `"View Version History"`

## 8. Self-Verification Workflow

- Inspect rendered UI via browser across desktop (`1440x900`) and mobile (`390x844`) viewports
- Verify sidebar toggle, KPI alignment, zero horizontal overflow
- Run mobile drawer behavior, button sizing, text truncation

---

**This file is non-negotiable for all UI development on this dashboard.**
