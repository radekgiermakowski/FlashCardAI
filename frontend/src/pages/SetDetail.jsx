/**
 * SetDetail Page
 *
 * Shows all flashcards in a set with options to add,
 * edit, delete cards, and start learning.
 */

import { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import {
    getSet,
    deleteCard,
    getSetLearningProgress,
    updateSet,
} from '../api/client';
import FlashCard from '../components/FlashCard';
import {
    ArrowLeft,
    Plus,
    GraduationCap,
    BookOpen,
    Pencil,
    Check,
    X,
} from 'lucide-react';

function SetDetail() {
    const { id } = useParams();
    const navigate = useNavigate();
    const [set, setSet] = useState(null);
    const [loading, setLoading] = useState(true);
    const [editing, setEditing] = useState(false);
    const [editName, setEditName] = useState('');
    const [editDesc, setEditDesc] = useState('');
    const [randomProgress, setRandomProgress] = useState(null);

    useEffect(() => {
        loadSet();
    }, [id]);

    const loadSet = async () => {
        try {
            const res = await getSet(id);
            setSet(res.data);
            setEditName(res.data.name);
            setEditDesc(res.data.description);
            try {
                const progressRes = await getSetLearningProgress(
                    parseInt(id, 10),
                    'random_loop'
                );
                setRandomProgress(progressRes.data || null);
            } catch (progressErr) {
                console.error('Failed to load random loop progress:', progressErr);
                setRandomProgress(null);
            }
        } catch (err) {
            console.error('Failed to load set:', err);
        } finally {
            setLoading(false);
        }
    };

    const handleDeleteCard = async (cardId) => {
        if (!confirm('Delete this flashcard?')) return;
        try {
            await deleteCard(cardId);
            loadSet();
        } catch (err) {
            console.error('Failed to delete card:', err);
        }
    };

    const handleSaveEdit = async () => {
        try {
            await updateSet(id, { name: editName, description: editDesc });
            setEditing(false);
            loadSet();
        } catch (err) {
            console.error('Failed to update set:', err);
        }
    };

    if (loading) {
        return (
            <div className="space-y-6">
                <div className="shimmer h-10 w-64 rounded-xl" />
                <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
                    {[1, 2, 3].map((i) => (
                        <div key={i} className="shimmer h-72 rounded-2xl" />
                    ))}
                </div>
            </div>
        );
    }

    if (!set) {
        return (
            <div className="flex flex-col items-center py-24">
                <p className="text-surface-200/60">Set not found</p>
                <Link to="/" className="mt-4 text-primary-400 hover:underline">
                    Back to Dashboard
                </Link>
            </div>
        );
    }

    return (
        <div>
            {/* Back button */}
            <button
                onClick={() => navigate('/')}
                className="mb-6 flex items-center gap-2 text-sm text-surface-200/60 hover:text-primary-400 transition"
            >
                <ArrowLeft className="h-4 w-4" /> Back to Dashboard
            </button>

            {/* Header */}
            <div className="mb-8 flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
                <div className="flex items-center gap-4">
                    <div
                        className="flex h-14 w-14 items-center justify-center rounded-2xl"
                        style={{ backgroundColor: `${set.color}20` }}
                    >
                        <BookOpen className="h-7 w-7" style={{ color: set.color }} />
                    </div>
                    <div>
                        {editing ? (
                            <div className="space-y-2">
                                <input
                                    type="text"
                                    value={editName}
                                    onChange={(e) => setEditName(e.target.value)}
                                    className="rounded-lg border border-surface-700 bg-surface-900 px-3 py-1.5 text-lg font-bold text-surface-100 focus:border-primary-500 focus:outline-none"
                                    autoFocus
                                />
                                <input
                                    type="text"
                                    value={editDesc}
                                    onChange={(e) => setEditDesc(e.target.value)}
                                    className="block rounded-lg border border-surface-700 bg-surface-900 px-3 py-1 text-sm text-surface-200/80 focus:border-primary-500 focus:outline-none"
                                    placeholder="Description"
                                />
                                <div className="flex gap-2">
                                    <button
                                        onClick={handleSaveEdit}
                                        className="rounded-lg bg-success-500/20 p-1.5 text-success-400 hover:bg-success-500/30"
                                    >
                                        <Check className="h-4 w-4" />
                                    </button>
                                    <button
                                        onClick={() => setEditing(false)}
                                        className="rounded-lg bg-danger-500/20 p-1.5 text-danger-400 hover:bg-danger-500/30"
                                    >
                                        <X className="h-4 w-4" />
                                    </button>
                                </div>
                            </div>
                        ) : (
                            <>
                                <div className="flex items-center gap-2">
                                    <h1 className="text-2xl font-bold text-surface-100">
                                        {set.name}
                                    </h1>
                                    <button
                                        onClick={() => setEditing(true)}
                                        className="rounded-lg p-1.5 text-surface-200/40 hover:bg-surface-800 hover:text-surface-100 transition"
                                        title="Edit set"
                                    >
                                        <Pencil className="h-4 w-4" />
                                    </button>
                                </div>
                                <p className="text-sm text-surface-200/60">
                                    {set.description || 'No description'} · {set.cards.length} cards
                                </p>
                            </>
                        )}
                    </div>
                </div>

                <div className="flex gap-3">
                    {randomProgress && !randomProgress.plan_complete && (
                        <Link
                            to={`/sets/${id}/learn`}
                            className="flex items-center gap-2 rounded-xl border border-accent-500/40 bg-accent-500/10 px-4 py-2.5 text-sm font-medium text-accent-300 hover:bg-accent-500/20 transition"
                            id="resume-random-loop-btn"
                        >
                            <GraduationCap className="h-4 w-4" /> Resume Learning
                        </Link>
                    )}
                    <Link
                        to={`/sets/${id}/add-card`}
                        className="flex items-center gap-2 rounded-xl border border-primary-500/30 px-4 py-2.5 text-sm font-medium text-primary-400 hover:bg-primary-500/10 transition"
                        id="add-card-btn"
                    >
                        <Plus className="h-4 w-4" /> Add Card
                    </Link>
                    {set.cards.length > 0 && (
                        <Link
                            to={`/sets/${id}/learn`}
                            className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-primary-500 to-accent-500 px-5 py-2.5 text-sm font-semibold text-white shadow-lg shadow-primary-500/25 hover:shadow-primary-500/40 transition"
                            id="start-learn-btn"
                        >
                            <GraduationCap className="h-4 w-4" /> Start Learning
                        </Link>
                    )}
                </div>
            </div>

            {/* Empty state */}
            {set.cards.length === 0 && (
                <div className="flex flex-col items-center py-20 animate-fade-in">
                    <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-surface-800">
                        <Plus className="h-8 w-8 text-surface-200/40" />
                    </div>
                    <p className="mb-2 text-lg font-medium text-surface-100">No cards yet</p>
                    <p className="mb-6 text-sm text-surface-200/60">
                        Add your first flashcard to this set
                    </p>
                    <Link
                        to={`/sets/${id}/add-card`}
                        className="rounded-xl bg-primary-500 px-6 py-3 text-sm font-semibold text-white hover:bg-primary-600 transition"
                    >
                        Add First Card
                    </Link>
                </div>
            )}

            {/* Cards grid */}
            {set.cards.length > 0 && (
                <>
                    {randomProgress && !randomProgress.plan_complete && (
                        <div
                            className="mb-5 rounded-xl border border-accent-500/30 bg-accent-500/10 px-4 py-3 text-sm"
                            id="random-loop-progress-badge"
                        >
                            <p className="text-accent-200">
                                Random Loop: mastered{' '}
                                <span className="font-semibold">
                                    {randomProgress.cards_mastered_total}
                                </span>
                                /{randomProgress.cards_total} cards, subset{' '}
                                {randomProgress.current_subset_index}
                            </p>
                        </div>
                    )}
                    <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
                        {set.cards.map((card) => (
                            <FlashCard
                                key={card.id}
                                card={card}
                                showControls
                                onDelete={handleDeleteCard}
                            />
                        ))}
                    </div>
                </>
            )}
        </div>
    );
}

export default SetDetail;
