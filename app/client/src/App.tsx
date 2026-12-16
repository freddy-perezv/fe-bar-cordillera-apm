import { createBrowserRouter, NavLink, Outlet, RouterProvider } from 'react-router';
import { lazy, Suspense, useState } from 'react';
import { Button, Sheet, SheetContent, SheetHeader, SheetTitle, useIsMobile } from '@databricks/appkit-ui/react';
import { Menu } from 'lucide-react';
import { ControlTower } from './pages/ControlTower';
const TruckDetail = lazy(() => import('./pages/TruckDetail').then((m) => ({ default: m.TruckDetail })));
const WorkOrders = lazy(() => import('./pages/WorkOrders').then((m) => ({ default: m.WorkOrders })));
const WhatIf = lazy(() => import('./pages/WhatIf').then((m) => ({ default: m.WhatIf })));
const Copilot = lazy(() => import('./pages/Copilot').then((m) => ({ default: m.Copilot })));
const AskGenie = lazy(() => import('./pages/AskGenie').then((m) => ({ default: m.AskGenie })));
const Governance = lazy(() => import('./pages/Governance').then((m) => ({ default: m.Governance })));
import { brand } from './theme';

const LINKS: [string, string][] = [
  ['/', 'Control Tower'],
  ['/work-orders', 'Work Orders'],
  ['/what-if', 'What-if'],
  ['/copilot', 'Maintenance Copilot'],
  ['/genie', 'Ask Genie'],
  ['/governance', 'Governance & Data Health'],
];

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-1.5 rounded-md text-sm font-medium transition-colors ${isActive ? 'bg-white/15 text-white' : 'text-white/80 hover:bg-white/10 hover:text-white'}`;
const mobileLinkClass = ({ isActive }: { isActive: boolean }) =>
  `block px-3 py-2 rounded-md text-sm font-medium ${isActive ? 'bg-primary text-primary-foreground' : 'text-foreground hover:bg-muted'}`;

function Nav({ className, cls, onClick }: { className?: string; cls: typeof linkClass; onClick?: () => void }) {
  return (
    <nav className={className} aria-label="Main">
      {LINKS.map(([to, label]) => (
        <NavLink key={to} to={to} end={to === '/'} className={cls} onClick={onClick}>
          {label}
        </NavLink>
      ))}
    </nav>
  );
}

function Layout() {
  const isMobile = useIsMobile();
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen flex flex-col">
      <a href="#main" className="skip-link">Skip to content</a>
      <header className="px-4 md:px-6 py-3 flex items-center gap-4" style={{ background: brand.navy }}>
        <img src="/cm_logo.svg" alt="" width={36} height={36} />
        <div className="leading-tight mr-2">
          <div className="text-white font-semibold">Cordillera Minerals</div>
          <div className="text-xs" style={{ color: '#E3B88E' }}>APM Control Tower</div>
        </div>
        <Nav className="hidden lg:flex gap-1" cls={linkClass} />
        <div className="ml-auto hidden md:block text-xs text-white/70">Synthetic data · fictional customer</div>
        <div className="ml-auto lg:hidden">
          <Sheet open={open && isMobile !== undefined} onOpenChange={setOpen}>
            <Button variant="ghost" size="icon" onClick={() => setOpen(true)} className="text-white">
              <Menu className="h-5 w-5" />
              <span className="sr-only">Open navigation</span>
            </Button>
            <SheetContent side="left">
              <SheetHeader><SheetTitle>Navigation</SheetTitle></SheetHeader>
              <Nav className="flex flex-col gap-1" cls={mobileLinkClass} onClick={() => setOpen(false)} />
            </SheetContent>
          </Sheet>
        </div>
      </header>
      <main id="main" className="flex-1 p-4 md:p-6 max-w-[1600px] w-full mx-auto">
        <Suspense fallback={<div role="status" className="text-sm" style={{ color: brand.slate }}>Loading…</div>}>
          <Outlet />
        </Suspense>
      </main>
      <footer className="px-6 py-3 text-xs" style={{ color: brand.slate }}>
        Cordillera Minerals is a fictional company. All data is synthetic; impact figures are simulated, to be validated in pilot with customer baseline. Built on Databricks.
      </footer>
    </div>
  );
}

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: '/', element: <ControlTower /> },
      { path: '/truck/:id', element: <TruckDetail /> },
      { path: '/work-orders', element: <WorkOrders /> },
      { path: '/what-if', element: <WhatIf /> },
      { path: '/copilot', element: <Copilot /> },
      { path: '/genie', element: <AskGenie /> },
      { path: '/governance', element: <Governance /> },
    ],
  },
]);

export default function App() {
  return <RouterProvider router={router} />;
}
