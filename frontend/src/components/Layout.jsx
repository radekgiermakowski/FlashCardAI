/**
 * Layout Component
 *
 * App shell with a fixed sidebar navigation and a content area.
 * Uses glassmorphism styling for a premium feel.
 */

import { Outlet, NavLink, useLocation } from 'react-router-dom';
import {
    LayoutDashboard,
    BookOpen,
    ArrowDownUp,
    Sparkles,
} from 'lucide-react';

/** Navigation link items */
const NAV_ITEMS = [
    { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
    { to: '/import-export', icon: ArrowDownUp, label: 'Import / Export' },
];

function Layout() {
    const location = useLocation();

    return (
        <div className="flex min-h-screen">
            {/* --- Sidebar --- */}
            <aside className="fixed left-0 top-0 z-40 flex h-screen w-64 flex-col border-r border-surface-800 bg-surface-950/80 backdrop-blur-xl">
                {/* Logo */}
                <div className="flex items-center gap-3 px-6 py-6">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-primary-500 to-accent-500">
                        <Sparkles className="h-5 w-5 text-white" />
                    </div>
                    <div>
                        <h1 className="text-lg font-bold gradient-text">FlashMind</h1>
                        <p className="text-xs text-surface-200/60">AI Flashcards</p>
                    </div>
                </div>

                {/* Nav Links */}
                <nav className="mt-4 flex flex-1 flex-col gap-1 px-3">
                    {NAV_ITEMS.map(({ to, icon: Icon, label }) => (
                        <NavLink
                            key={to}
                            to={to}
                            end={to === '/'}
                            className={({ isActive }) =>
                                `flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-medium transition-all duration-200 ${isActive
                                    ? 'bg-primary-500/15 text-primary-400 shadow-lg shadow-primary-500/5'
                                    : 'text-surface-200/70 hover:bg-surface-800/50 hover:text-surface-100'
                                }`
                            }
                        >
                            <Icon className="h-4.5 w-4.5" />
                            {label}
                        </NavLink>
                    ))}
                </nav>

                {/* Footer */}
                <div className="border-t border-surface-800 px-6 py-4">
                    <p className="text-xs text-surface-200/40">
                        Powered by Gemini 2.5
                    </p>
                </div>
            </aside>

            {/* --- Main Content --- */}
            <main className="ml-64 flex-1 px-8 py-6">
                <div className="mx-auto max-w-6xl animate-fade-in">
                    <Outlet />
                </div>
            </main>
        </div>
    );
}

export default Layout;
