import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  FlaskConical,
  Home,
  Menu,
  MessageSquare,
  PlaySquare,
  Settings,
  ShieldAlert,
  Users,
  X,
} from 'lucide-react';
import { api } from '../services/api';
import { StatusBadge } from '../components/ui';
import { clsx } from '../utils/format';
import { isPendingHandoverStatus } from '../utils/plainLanguage';

interface NavItem {
  to: string;
  label: string;
  icon: typeof Home;
  end?: boolean;
  showPendingCount?: boolean;
}

const NAV_GROUPS: Array<{ heading: string; items: NavItem[] }> = [
  {
    heading: 'Work',
    items: [
      { to: '/', label: 'Today', icon: Home, end: true },
      { to: '/leads', label: 'Leads', icon: Users },
      { to: '/conversations', label: 'Conversations', icon: MessageSquare },
      { to: '/reviews', label: 'Human Review', icon: ShieldAlert, showPendingCount: true },
      { to: '/meetings', label: 'Meetings', icon: CalendarDays },
    ],
  },
  {
    heading: 'Testing',
    items: [
      { to: '/simulator', label: 'Lead Simulator', icon: PlaySquare },
      { to: '/evaluation', label: 'Evaluation Lab', icon: FlaskConical },
    ],
  },
  {
    heading: 'System',
    items: [
      { to: '/logs', label: 'Activity Logs', icon: Activity },
      { to: '/errors', label: 'Error Queue', icon: AlertTriangle },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
];

function getSectionName(pathname: string): string {
  if (pathname === '/') return 'Today';
  if (pathname.startsWith('/leads')) return 'Leads';
  if (pathname.startsWith('/conversations')) return 'Conversations';
  if (pathname.startsWith('/reviews')) return 'Human Review';
  if (pathname.startsWith('/meetings')) return 'Meetings';
  if (pathname.startsWith('/simulator')) return 'Lead Simulator';
  if (pathname.startsWith('/evaluation')) return 'Evaluation Lab';
  if (pathname.startsWith('/logs')) return 'Activity Logs';
  if (pathname.startsWith('/errors')) return 'Error Queue';
  if (pathname.startsWith('/settings')) return 'Settings';
  return 'LeadPilot AI';
}

function BrandMark({ collapsed }: { collapsed: boolean }) {
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[6px] bg-[#175CD3] text-white">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2">
          <path d="M4 17L10 11L14 15L20 7" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M15 7H20V12" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      {!collapsed && (
        <div className="min-w-0">
          <div className="truncate text-[14px] font-semibold leading-tight text-[#101828]">
            LeadPilot AI
          </div>
          <div className="truncate text-[12px] font-normal leading-tight text-[#475467]">
            Sales enquiries
          </div>
        </div>
      )}
    </div>
  );
}

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  const healthQuery = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 30000,
  });

  // Same endpoint and OPEN/ACCEPTED filter used on Today so counts always agree.
  const reviewsQuery = useQuery({
    queryKey: ['reviews', ''],
    queryFn: () => api.listReviews(),
    refetchInterval: 30000,
  });

  const pendingReviewCount = (reviewsQuery.data?.items ?? []).filter((r) =>
    isPendingHandoverStatus(r.status)
  ).length;

  const isLive = healthQuery.data?.llm.is_live_llm ?? false;
  const fallbackReason = healthQuery.data?.llm.fallback_reason ?? undefined;
  const sectionName = getSectionName(location.pathname);

  const renderSidebar = (isMobileDrawer: boolean) => {
    const isCollapsed = collapsed && !isMobileDrawer;
    return (
      <div className="flex h-full flex-col bg-white">
        <div className="flex h-14 items-center justify-between border-b border-[#E4E7EC] px-3.5">
          <BrandMark collapsed={isCollapsed} />
          {!isMobileDrawer && (
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="hidden rounded-[6px] p-1 text-[#475467] hover:bg-[#F2F4F7] hover:text-[#101828] lg:inline-flex cursor-pointer"
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
            </button>
          )}
          {isMobileDrawer && (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation menu"
              className="rounded-[6px] p-1 text-[#475467] hover:bg-[#F2F4F7] hover:text-[#101828] cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-3" aria-label="Main navigation">
          {NAV_GROUPS.map((group) => (
            <div key={group.heading} className="space-y-0.5">
              {!isCollapsed && (
                <div className="px-2.5 pb-1 text-[12px] font-medium text-[#475467]">
                  {group.heading}
                </div>
              )}
              {group.items.map(({ to, label, icon: Icon, end, showPendingCount }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  onClick={() => setMobileOpen(false)}
                  title={isCollapsed ? label : undefined}
                  className={({ isActive }) =>
                    clsx(
                      'relative flex items-center gap-2.5 rounded-[6px] px-2.5 py-2 text-[14px] font-medium transition-colors',
                      isActive
                        ? 'bg-[#EFF4FF] text-[#1849A9]'
                        : 'text-[#344054] hover:bg-[#F9FAFB] hover:text-[#101828]',
                      isCollapsed && 'justify-center px-2'
                    )
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {!isCollapsed && <span className="flex-1 truncate">{label}</span>}
                  {showPendingCount && pendingReviewCount > 0 && !isCollapsed && (
                    <span
                      aria-label={`${pendingReviewCount} pending human reviews`}
                      className="inline-flex items-center justify-center rounded-[4px] border border-[#FECDCA] bg-[#FEF3F2] px-1.5 py-0.5 text-[12px] font-semibold leading-none tabular-nums text-[#B42318]"
                    >
                      {pendingReviewCount}
                    </span>
                  )}
                  {showPendingCount && pendingReviewCount > 0 && isCollapsed && (
                    <>
                      <span
                        aria-hidden="true"
                        className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-[#B42318]"
                      />
                      <span className="sr-only">{pendingReviewCount} pending human reviews</span>
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        {!isCollapsed && (
          <div className="border-t border-[#E4E7EC] px-3.5 py-3 text-[12px] font-normal text-[#475467]">
            Synthetic demo records only
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="flex min-h-screen bg-[#F9FAFB] text-[#101828]">
      <aside
        className={clsx(
          'hidden shrink-0 border-r border-[#E4E7EC] bg-white lg:flex lg:flex-col',
          collapsed ? 'w-16' : 'w-[232px]'
        )}
      >
        {renderSidebar(false)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-[#101828]/30"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[85vw] border-r border-[#E4E7EC] bg-white shadow-lg">
            {renderSidebar(true)}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-[#E4E7EC] bg-white px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-[6px] p-1.5 text-[#475467] hover:bg-[#F2F4F7] hover:text-[#101828] lg:hidden cursor-pointer"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="truncate text-[14px] font-medium text-[#475467]">
              {sectionName}
            </span>
          </div>

          <div className="flex shrink-0 items-center" title={fallbackReason}>
            <StatusBadge
              dot
              tone={isLive ? 'success' : 'warm'}
              label={isLive ? 'Live AI' : 'Offline simulation'}
            />
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1280px] flex-1 px-4 py-5 sm:px-6 sm:py-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
