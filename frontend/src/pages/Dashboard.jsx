/**
 * Dashboard Page
 *
 * Landing page showing all flashcard sets in a responsive grid.
 * Includes a "Create Set" dialog and empty state.
 */

import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { getSets, createSet, deleteSet, searchCards } from '../api/client';
import SetCard from '../components/SetCard';
import { Plus, Sparkles, X, Search, Loader2 } from 'lucide-react';

/** Preset colors for new sets */
const COLOR_OPTIONS = [
    '#6366f1', '#8b5cf6', '#ec4899', '#f43f5e',
    '#f59e0b', '#22c55e', '#06b6d4', '#3b82f6',
];

function Dashboard() {
    const navigate = useNavigate();
    const [sets, setSets] = useState([]);
    const [loading, setLoading] = useState(true);
    const [searchQuery, setSearchQuery] = useState('');
    const [searchResults, setSearchResults] = useState([]);
    const [searchLoading, setSearchLoading] = useState(false);
    const [searchPerformed, setSearchPerformed] = useState(false);
    const [searchError, setSearchError] = useState('');
    const [showModal, setShowModal] = useState(false);
    const [newSet, setNewSet] = useState({
        name: '',
        description: '',
        color: '#6366f1',
    });

    /* Fetch all sets on mount */
    useEffect(() => {
        loadSets();
    }, []);

    const loadSets = async () => {
        try {
            const res = await getSets();
            setSets(res.data);
        } catch (err) {
            console.error('Failed to load sets:', err);
        } finally {
            setLoading(false);
        }
    };

    const handleCreate = async () => {
        if (!newSet.name.trim()) return;
        try {
            await createSet(newSet);
            setShowModal(false);
            setNewSet({ name: '', description: '', color: '#6366f1' });
            loadSets();
        } catch (err) {
            console.error('Failed to create set:', err);
        }
    };

    const handleDelete = async (id) => {
        if (!confirm('Delete this set and all its cards?')) return;
        try {
            await deleteSet(id);
            loadSets();
        } catch (err) {
            console.error('Failed to delete set:', err);
        }
    };

    const handleSearch = async (e) => {
        e.preventDefault();
        const phrase = searchQuery.trim();
        if (!phrase) {
            setSearchResults([]);
            setSearchPerformed(false);
            setSearchError('');
            return;
        }

        setSearchLoading(true);
        setSearchError('');
        try {
            const res = await searchCards(phrase);
            setSearchResults(res.data);
            setSearchPerformed(true);
        } catch (err) {
            console.error('Failed to search cards:', err);
            setSearchResults([]);
            setSearchPerformed(true);
            setSearchError(
                err.response?.data?.detail ||
                    'Search failed. Please try again.'
            );
        } finally {
            setSearchLoading(false);
        }
    };

    return (
        <div>
            {/* Header */}
            <div className="mb-8 flex items-center justify-between">
                <div>
                    <h1 className="text-3xl font-bold text-surface-100">
                        Your <span className="gradient-text">Flashcard Sets</span>
                    </h1>
                    <p className="mt-1 text-surface-200/60">
                        {sets.length} {sets.length === 1 ? 'set' : 'sets'} total
                    </p>
                </div>
                <button
                    onClick={() => setShowModal(true)}
                    className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-primary-500 to-primary-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-primary-500/25 transition-all hover:shadow-primary-500/40 hover:scale-105 active:scale-95"
                    id="create-set-btn"
                >
                    <Plus className="h-4 w-4" />
                    New Set
                </button>
            </div>

            {/* Global flashcard search */}
            <div className="mb-8 glass rounded-2xl p-5">
                <h2 className="text-sm font-semibold uppercase tracking-wider text-surface-200/70">
                    Search Existing Flashcards
                </h2>
                <p className="mt-1 text-sm text-surface-200/50">
                    Search phrase across all sets.
                </p>

                <form
                    onSubmit={handleSearch}
                    className="mt-4 flex flex-col gap-3 md:flex-row"
                >
                    <div className="relative flex-1">
                        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-surface-200/40" />
                        <input
                            type="text"
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            placeholder="Type phrase, e.g. break the ice"
                            className="w-full rounded-xl border border-surface-700 bg-surface-900 py-3 pl-10 pr-4 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition"
                            id="dashboard-card-search-input"
                        />
                    </div>

                    <div className="flex gap-2">
                        <button
                            type="submit"
                            disabled={searchLoading}
                            className="flex min-w-28 items-center justify-center gap-2 rounded-xl bg-primary-500 px-4 py-3 text-sm font-semibold text-white hover:bg-primary-600 disabled:opacity-60 transition"
                            id="dashboard-card-search-btn"
                        >
                            {searchLoading ? (
                                <Loader2 className="h-4 w-4 animate-spin" />
                            ) : (
                                <Search className="h-4 w-4" />
                            )}
                            Search
                        </button>
                        <button
                            type="button"
                            onClick={() => {
                                setSearchQuery('');
                                setSearchResults([]);
                                setSearchPerformed(false);
                                setSearchError('');
                            }}
                            className="rounded-xl border border-surface-700 px-4 py-3 text-sm font-medium text-surface-200/70 hover:bg-surface-800 transition"
                            id="dashboard-card-search-clear-btn"
                        >
                            Clear
                        </button>
                    </div>
                </form>

                {searchError && (
                    <div className="mt-4 rounded-xl border border-danger-500/30 bg-danger-500/10 px-4 py-3 text-sm text-danger-400">
                        {searchError}
                    </div>
                )}

                {searchPerformed && !searchLoading && !searchError && (
                    <div className="mt-4">
                        {searchResults.length > 0 ? (
                            <>
                                <p className="mb-3 text-sm text-surface-200/60">
                                    Found {searchResults.length}{' '}
                                    {searchResults.length === 1
                                        ? 'flashcard'
                                        : 'flashcards'}
                                    .
                                </p>
                                <div className="space-y-3">
                                    {searchResults.map((card) => (
                                        <button
                                            key={card.id}
                                            onClick={() => navigate(`/sets/${card.set_id}`)}
                                            className="w-full rounded-xl border border-surface-700 bg-surface-900/70 p-4 text-left transition hover:border-primary-500/60 hover:bg-surface-800/80"
                                            id={`search-result-card-${card.id}`}
                                        >
                                            <p className="text-xs uppercase tracking-wider text-accent-300/80">
                                                Set: {card.set_name}
                                            </p>
                                            <p className="mt-1 text-base font-semibold text-surface-100">
                                                {card.phrase}
                                            </p>
                                            <p className="mt-2 text-sm text-surface-200/75">
                                                {card.explanation}
                                            </p>
                                            <p className="mt-2 text-sm italic text-surface-200/60">
                                                {card.example_sentence}
                                            </p>
                                        </button>
                                    ))}
                                </div>
                            </>
                        ) : (
                            <div
                                className="rounded-xl border border-warning-500/30 bg-warning-500/10 px-4 py-3 text-sm text-warning-300"
                                id="dashboard-card-search-empty-state"
                            >
                                Flashcard related to "{searchQuery.trim()}" does
                                not exist in the database.
                            </div>
                        )}
                    </div>
                )}
            </div>

            {/* Loading state */}
            {loading && (
                <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
                    {[1, 2, 3].map((i) => (
                        <div key={i} className="shimmer h-52 rounded-2xl" />
                    ))}
                </div>
            )}

            {/* Empty state */}
            {!loading && sets.length === 0 && (
                <div className="flex flex-col items-center justify-center py-24 animate-fade-in">
                    <div className="mb-6 flex h-20 w-20 items-center justify-center rounded-2xl bg-primary-500/10">
                        <Sparkles className="h-10 w-10 text-primary-400 animate-pulse-soft" />
                    </div>
                    <h2 className="mb-2 text-xl font-semibold text-surface-100">
                        No sets yet
                    </h2>
                    <p className="mb-6 text-surface-200/60">
                        Create your first flashcard set to get started!
                    </p>
                    <button
                        onClick={() => setShowModal(true)}
                        className="rounded-xl bg-primary-500 px-6 py-3 text-sm font-semibold text-white hover:bg-primary-600 transition"
                    >
                        Create Your First Set
                    </button>
                </div>
            )}

            {/* Sets grid */}
            {!loading && sets.length > 0 && (
                <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
                    {sets.map((set) => (
                        <SetCard key={set.id} set={set} onDelete={handleDelete} />
                    ))}
                </div>
            )}

            {/* --- Create Set Modal --- */}
            {showModal && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm animate-fade-in">
                    <div className="glass w-full max-w-md rounded-2xl p-8 animate-bounce-in">
                        <div className="mb-6 flex items-center justify-between">
                            <h2 className="text-xl font-bold text-surface-100">
                                Create New Set
                            </h2>
                            <button
                                onClick={() => setShowModal(false)}
                                className="rounded-lg p-2 text-surface-200/60 hover:bg-surface-800 hover:text-surface-100 transition"
                            >
                                <X className="h-5 w-5" />
                            </button>
                        </div>

                        <div className="space-y-4">
                            <div>
                                <label className="mb-1 block text-sm font-medium text-surface-200/80">
                                    Set Name
                                </label>
                                <input
                                    type="text"
                                    value={newSet.name}
                                    onChange={(e) =>
                                        setNewSet({ ...newSet, name: e.target.value })
                                    }
                                    placeholder="e.g., English Idioms"
                                    className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition"
                                    id="set-name-input"
                                    autoFocus
                                />
                            </div>

                            <div>
                                <label className="mb-1 block text-sm font-medium text-surface-200/80">
                                    Description (optional)
                                </label>
                                <textarea
                                    value={newSet.description}
                                    onChange={(e) =>
                                        setNewSet({ ...newSet, description: e.target.value })
                                    }
                                    placeholder="What's this set about?"
                                    rows={2}
                                    className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition resize-none"
                                />
                            </div>

                            <div>
                                <label className="mb-2 block text-sm font-medium text-surface-200/80">
                                    Color
                                </label>
                                <div className="flex gap-2">
                                    {COLOR_OPTIONS.map((color) => (
                                        <button
                                            key={color}
                                            onClick={() => setNewSet({ ...newSet, color })}
                                            className={`h-8 w-8 rounded-full transition-all ${newSet.color === color
                                                    ? 'ring-2 ring-offset-2 ring-offset-surface-900 scale-110'
                                                    : 'hover:scale-110'
                                                }`}
                                            style={{
                                                backgroundColor: color,
                                                ringColor: color,
                                            }}
                                        />
                                    ))}
                                </div>
                            </div>
                        </div>

                        <div className="mt-8 flex justify-end gap-3">
                            <button
                                onClick={() => setShowModal(false)}
                                className="rounded-xl px-5 py-2.5 text-sm font-medium text-surface-200/70 hover:text-surface-100 transition"
                            >
                                Cancel
                            </button>
                            <button
                                onClick={handleCreate}
                                disabled={!newSet.name.trim()}
                                className="rounded-xl bg-primary-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-primary-600 disabled:opacity-40 disabled:cursor-not-allowed transition"
                                id="create-set-submit"
                            >
                                Create Set
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}

export default Dashboard;
