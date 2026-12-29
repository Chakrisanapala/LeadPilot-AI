import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  FlaskConical,
  LayoutDashboard,
  Menu,
  MessageSquare,
  PlaySquare,
  Settings,
  ShieldAlert,
  Users,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { ProviderBadge } from '../components/Badges';
import { clsx } from '../utils/format';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/leads', label: 'Leads', icon: Users },
  { to: '/simulator', label: 'Lead Simulator', icon: PlaySquare },
  { to: '/conversations', label: 'Conversations', icon: MessageSquare },
  { to: '/reviews', label: 'Human Review', icon: ShieldAlert },
  { to: '/meetings', label: 'Meetings', icon: CalendarDays },
  { to: '/evaluation', label: 'Evaluation Lab', icon: FlaskConical },
  { to: '/logs', label: 'Activity Logs', icon: Activity },
  { to: '/errors', label: 'Error Queue', icon: AlertTriangle },
  { to: '/settings', label: 'Settings', icon: Settings },
];

function BrandMark({ collapsed }: { collapsed: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-xs">
        <svg viewBox="0 0 24 24" className="h-4.5 w-4.5" fill="none" stroke="currentColor" strokeWidth="2.2">
          <path d="M4 17L10 11L14 15L20 7" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M15 7H20V12" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      {!collapsed && (
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold tracking-tight text-slate-900">LeadPilot AI</div>
          <div className="truncate text-[11px] text-slate-500">Sales Automation CRM</div>
        </div>
      )}
    </div>
  );
}

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 30000,
  });

  const isLive = healthQuery.data?.llm.is_live_llm ?? false;
  const fallbackReason = healthQuery.data?.llm.fallback_reason;

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-slate-200 px-4">
        <BrandMark collapsed={collapsed} />
        <button
          type="button"
          onClick={() => setCollapsed((c) => !c)}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="hidden rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 lg:inline-flex"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
          className="rounded-md p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3" aria-label="Main navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              clsx(
                'flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors',
                isActive
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
                collapsed && 'lg:justify-center lg:px-2'
              )
            }
            title={collapsed ? label : undefined}
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span className={clsx('truncate', collapsed && 'lg:hidden')}>{label}</span>
          </NavLink>
        ))}
      </nav>
      {!collapsed && (
        <div className="border-t border-slate-200 p-3 text-[11px] text-slate-500">
          <div className="font-medium text-slate-700">Prewise Digital Assessment</div>
          <div className="mt-0.5">Synthetic data &bull; Human-in-the-loop</div>
        </div>
      )}
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      {/* Desktop sidebar */}
      <aside
        className={clsx(
          'hidden shrink-0 border-r border-slate-200 bg-white transition-all duration-150 lg:flex lg:flex-col',
          collapsed ? 'w-16' : 'w-60'
        )}
      >
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-slate-900/30" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 bg-white shadow-lg">{sidebarContent}</aside>
        </div>
      )}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-slate-200 bg-white/95 px-4 backdrop-blur-xs sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden text-xs text-slate-500 sm:block">
              <span className="font-medium text-slate-800">Prompt:</span>{' '}
              <span className="font-mono uppercase">{healthQuery.data?.llm.active_prompt_version ?? '—'}</span>
              <span className="mx-2 text-slate-300">|</span>
              <span className="font-medium text-slate-800">DB:</span>{' '}
              <span>{healthQuery.data?.database.dialect ?? '—'}</span>
              <span className="mx-2 text-slate-300">|</span>
              <span className="font-medium text-slate-800">Calendar:</span>{' '}
              <span className="capitalize">{healthQuery.data?.adapters.calendar ?? '—'}</span>
            </div>
          </div>

          <div className="flex items-center gap-3" title={fallbackReason ?? undefined}>
            <ProviderBadge isLive={isLive} />
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
