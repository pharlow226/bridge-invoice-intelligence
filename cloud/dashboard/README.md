# Automatrik Dashboard - Release 3 (Enterprise Cloud)

**Production-grade Next.js enterprise invoice management dashboard** following institutional design standards from Linear, Vercel, and Pinpoint.

## 🏗️ Architecture

```
cloud/dashboard/
├── CLAUDE.md              ← Strict enterprise UI design rules
├── .mcp.json              ← MCP server configuration (shadcn, Playwright)
├── package.json
├── next.config.ts
├── tailwind.config.ts
├── postcss.config.js
├── tsconfig.json
├── src/
│   ├── app/
│   │   ├── layout.tsx          ← App shell with collapsible sidebar
│   │   ├── page.tsx            ← Dashboard overview
│   │   ├── deployment/
│   │   │   └── page.tsx        ← Cloud vs Self-Hosted selector
│   │   ├── integrations/
│   │   │   └── page.tsx        ← Gmail, Drive, Local config
│   │   ├── scheduler/
│   │   │   └── page.tsx        ← Schedule management
│   │   ├── uploads/
│   │   │   └── page.tsx        ← Bulk ZIP upload
│   │   └── notifications/
│   │       └── page.tsx        ← Email + Slack config
│   ├── components/
│   │   ├── ui/                 ← shadcn/ui components
│   │   ├── sidebar.tsx         ← Collapsible app sidebar
│   │   └── metric-card.tsx     ← Pure typography KPI card
│   ├── lib/
│   │   └── utils.ts            ← Utility functions
│   └── styles/
│       └── globals.css         ← Tailwind + design tokens
└── public/

```

## 🚀 Quick Start

### 1. Install Dependencies

```bash
cd cloud/dashboard
npm install
# or yarn install
```

### 2. Configure shadcn/ui Components

```bash
npx shadcn-ui@latest init -d

# Select:
# - TypeScript: Yes
# - Use CSS Variables: Yes
# - Tailwind CSS: Yes (should be auto-detected)
# - Base color: Zinc
# - CSS directory: src/

# Then add essential components:
npx shadcn-ui@latest add sidebar button table card badge dialog sheet tabs select tooltip skeleton sonner input textarea
```

### 3. Set Up MCP Servers (For Claude Code / Cursor)

The `.mcp.json` file is pre-configured with:
- **shadcn/ui MCP:** Direct access to component registry
- **Playwright MCP:** Headless browser for visual verification
- **Context7 MCP:** Real-time framework documentation

Load in Claude Code:
1. Open project in Claude Code
2. Add `.mcp.json` to workspace
3. Restart agent to load MCP servers

### 4. Run Development Server

```bash
npm run dev
```

Navigate to `http://localhost:3000`

## 📐 Design System

### Enterprise Design Rules (CLAUDE.md)

All UI development **must** follow `CLAUDE.md`:

- ✅ shadcn/ui components only (no raw HTML divs or custom CSS)
- ✅ Collapsible sidebar with icon rail (`w-14`) in collapsed state
- ✅ Pure typography KPI cards (no decorative icon boxes)
- ✅ Zinc color palette (neutral, professional)
- ✅ 2-color chart discipline (blue + amber only)
- ✅ Semantic badges for status (emerald/amber/red/zinc)
- ✅ Clean modal headers (no tinted icon boxes)
- ✅ Direct, functional copywriting (no marketing fluff)

### Color Palette

```
Light Mode:
  Canvas:        bg-zinc-50
  Cards/Surfaces: bg-white
  Borders:       border-zinc-200
  Text Primary:  text-zinc-900
  Text Muted:    text-zinc-500

Dark Mode:
  Canvas:        bg-zinc-950
  Cards/Surfaces: bg-zinc-900
  Borders:       border-zinc-800
  Text Primary:  text-zinc-50
  Text Muted:    text-zinc-400

Semantic:
  Approved:      emerald   bg-emerald-500/10 text-emerald-700
  Pending:       amber     bg-amber-500/10 text-amber-700
  Failed:        red       bg-red-500/10 text-red-700
  Draft:         zinc      bg-zinc-500/10 text-zinc-700
```

### Typography

```
Page Title:        text-2xl font-semibold text-zinc-900
Section Header:    text-lg font-semibold text-zinc-900
Metric (KPI):      text-2xl font-semibold tabular-nums text-zinc-900
Label:             text-xs font-medium text-zinc-500
Description:       text-sm text-zinc-500
Muted:             text-xs text-zinc-400
```

## 🎯 Key Components

### 1. Collapsible Sidebar (`components/sidebar.tsx`)

```tsx
// Expanded: w-60 with icon + text
// Collapsed: w-14 icon rail
// Mobile: Slide-over Sheet drawer
<Sidebar collapsible="icon" />
<SidebarTrigger />  // Hamburger button
```

### 2. Metric Card (`components/metric-card.tsx`)

Pure typography, no icon boxes:

```tsx
export function MetricCard({ title, value, description }) {
  return (
    <div className="bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 rounded-lg p-4">
      <span className="text-xs font-medium text-zinc-500">{title}</span>
      <div className="text-2xl font-semibold text-zinc-900 tabular-nums mt-1">
        {value}
      </div>
      {description && (
        <p className="text-xs text-zinc-500 mt-1">{description}</p>
      )}
    </div>
  );
}
```

### 3. Layout (`app/layout.tsx`)

App shell with sticky header + collapsible sidebar:

```tsx
<SidebarProvider>
  <Sidebar />
  <div className="flex flex-col flex-1">
    <header className="h-14 border-b border-zinc-200 bg-white sticky top-0 flex items-center px-4">
      <SidebarTrigger />
      <h1 className="text-lg font-semibold text-zinc-900">Automatrik</h1>
    </header>
    <main className="flex-1 bg-zinc-50 dark:bg-zinc-950 overflow-auto">
      {children}
    </main>
  </div>
</SidebarProvider>
```

## 📋 Dashboard Pages

### 1. Overview (`app/page.tsx`)

- KPI metric cards (pure typography)
- Recent activity feed
- Quick stats

### 2. Deployment (`app/deployment/page.tsx`)

- Cloud vs Self-Hosted selector
- Pricing tiers
- Feature comparison

### 3. Integrations (`app/integrations/page.tsx`)

- Gmail configuration
- Google Drive setup
- Local folder paths
- Integration test button

### 4. Scheduler (`app/scheduler/page.tsx`)

- Frequency selector (Hourly, Daily, Weekly)
- Time picker
- Timezone selector
- Schedule preview
- Run history

### 5. Uploads (`app/uploads/page.tsx`)

- Drag-and-drop ZIP upload
- Bulk processing
- Result summary (new/duplicates)

### 6. Notifications (`app/notifications/page.tsx`)

- Email configuration
- Slack webhook setup
- Notification preferences

## 🧪 Visual Verification with Playwright MCP

Before committing UI changes, verify the layout:

```bash
# In Claude Code / Cursor, with Playwright MCP loaded:

1. Run dev server: npm run dev
2. Open http://localhost:3000 with Playwright
3. Test desktop viewport (1440x900):
   - Sidebar toggle works
   - KPI cards render in horizontal strip
   - Zero horizontal overflow
4. Test mobile viewport (390x844):
   - Sidebar becomes Sheet drawer
   - Modal titles on single line
   - Buttons don't overflow
```

## 🛠️ Development Workflow

### Adding a New Page

1. Create folder: `app/feature/`
2. Create `page.tsx` with shadcn/ui components
3. Add navigation to sidebar in `components/sidebar.tsx`
4. Follow CLAUDE.md rules strictly
5. Run visual verification with Playwright
6. Commit with clear message

### Refactoring Existing Components

Use the **safe refactor prompt** (from CLAUDE.md):

```
Refactor UI styling to strictly follow CLAUDE.md:
1. Keep all business logic unchanged
2. Remove floating icon boxes, decorative icons
3. Upgrade to clean Pinpoint/Linear aesthetic
4. Replace custom CSS with shadcn/ui + Tailwind
5. Enforce tabular-nums on metrics
```

### Code Example: Clean Modal

```tsx
// WRONG (AI Slop):
<Dialog>
  <DialogContent>
    <div className="flex items-center gap-3 mb-4">
      <div className="w-10 h-10 rounded-lg bg-purple-100 flex items-center justify-center">
        <AlertCircle className="w-6 h-6 text-purple-600" />
      </div>
      <DialogTitle>Warning</DialogTitle>
    </div>
  </DialogContent>
</Dialog>

// CORRECT (Enterprise):
<Dialog>
  <DialogContent>
    <DialogHeader>
      <DialogTitle>Warning</DialogTitle>
      <DialogDescription>Confirm this action</DialogDescription>
    </DialogHeader>
    {errorMessage && (
      <div className="rounded-md border border-red-200 bg-red-50/50 p-4 dark:border-red-900/50">
        <p className="text-sm text-red-700">{errorMessage}</p>
      </div>
    )}
    <DialogFooter>
      <Button variant="outline">Cancel</Button>
      <Button>Confirm</Button>
    </DialogFooter>
  </DialogContent>
</Dialog>
```

## 📦 Build & Deploy

### Production Build

```bash
npm run build
npm run start
```

### Docker Deployment

```dockerfile
FROM node:20-alpine
WORKDIR /app
COPY package.json ./
RUN npm install
COPY . .
RUN npm run build
EXPOSE 3000
CMD ["npm", "start"]
```

## 🔗 Integration with Release 3 Backend

The dashboard connects to these APIs:

```
POST   /api/v1/validate           → Validate single invoice
POST   /api/v1/validate/batch     → Batch validation
POST   /api/v1/validate/pdf       → PDF extraction + validation
POST   /api/v1/upload/zip         → Bulk ZIP upload
GET    /api/v1/usage              → Get workspace usage
GET    /api/v1/pricing            → Get pricing tiers
POST   /api/v1/subscription/upgrade → Change subscription
GET    /api/v1/invoices           → List invoice history
```

## 📚 References

- **Design Guide:** [enterprise-ui-design-and-agent-rules-guide.md](../../../Downloads/enterprise-ui-design-and-agent-rules-guide.md)
- **UI Rules:** [CLAUDE.md](./CLAUDE.md)
- **shadcn/ui:** https://ui.shadcn.com
- **Next.js:** https://nextjs.org
- **Tailwind CSS:** https://tailwindcss.com
- **Lucide Icons:** https://lucide.dev

## 👥 Team

Built by Automatrik Solutions with Claude Code following institutional enterprise design standards.

---

**Status:** Production-Ready | **Version:** 3.0.0 | **Last Updated:** December 24, 2026
