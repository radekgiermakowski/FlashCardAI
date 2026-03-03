/**
 * SetCard Component
 *
 * Renders a preview card for a flashcard set on the dashboard.
 * Displays name, description, card count, and a colored accent bar.
 * Supports click-to-navigate and a delete action.
 */

import { useNavigate } from 'react-router-dom';
import { Trash2, BookOpen, ChevronRight } from 'lucide-react';

function SetCard({ set, onDelete }) {
    const navigate = useNavigate();

    return (
        <div
            className="glass glass-hover group relative cursor-pointer rounded-2xl p-6 transition-all duration-300 animate-slide-up"
            onClick={() => navigate(`/sets/${set.id}`)}
            role="button"
            tabIndex={0}
            id={`set-card-${set.id}`}
        >
            {/* Color accent bar */}
            <div
                className="absolute left-0 top-0 h-1 w-full rounded-t-2xl"
                style={{ backgroundColor: set.color }}
            />

            {/* Delete button */}
            <button
                onClick={(e) => {
                    e.stopPropagation();
                    onDelete(set.id);
                }}
                className="absolute right-4 top-4 rounded-lg p-2 text-surface-200/40 opacity-0 transition-all hover:bg-danger-500/20 hover:text-danger-400 group-hover:opacity-100"
                title="Delete set"
                id={`delete-set-${set.id}`}
            >
                <Trash2 className="h-4 w-4" />
            </button>

            {/* Set icon */}
            <div
                className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl"
                style={{ backgroundColor: `${set.color}20` }}
            >
                <BookOpen className="h-6 w-6" style={{ color: set.color }} />
            </div>

            {/* Set info */}
            <h3 className="mb-1 text-lg font-semibold text-surface-100 group-hover:text-primary-400 transition-colors">
                {set.name}
            </h3>
            <p className="mb-4 line-clamp-2 text-sm text-surface-200/60">
                {set.description || 'No description'}
            </p>

            {/* Footer */}
            <div className="flex items-center justify-between">
                <span className="rounded-full bg-surface-800/80 px-3 py-1 text-xs font-medium text-surface-200/80">
                    {set.card_count} {set.card_count === 1 ? 'card' : 'cards'}
                </span>
                <ChevronRight className="h-4 w-4 text-surface-200/40 transition-transform group-hover:translate-x-1 group-hover:text-primary-400" />
            </div>
        </div>
    );
}

export default SetCard;
