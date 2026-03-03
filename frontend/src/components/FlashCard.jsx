/**
 * FlashCard Component
 *
 * Interactive card with 3D flip animation.
 * Front shows the phrase; back shows explanation,
 * example sentence, and image.
 */

import { useState } from 'react';
import { RotateCcw, Trash2 } from 'lucide-react';

function FlashCard({ card, showControls = false, onEdit, onDelete }) {
    const [flipped, setFlipped] = useState(false);

    return (
        <div className="card-container relative h-72 w-full">
            <div
                className={`card-inner cursor-pointer ${flipped ? 'flipped' : ''}`}
                onClick={() => setFlipped(!flipped)}
            >
                {/* --- Front Side --- */}
                <div className="card-front glass flex flex-col items-center justify-center p-8">
                    <p className="mb-2 text-xs font-medium uppercase tracking-widest text-primary-400">
                        Phrase
                    </p>
                    <h3 className="text-center text-2xl font-bold text-surface-100">
                        {card.phrase}
                    </h3>
                    <p className="mt-4 text-xs text-surface-200/50">
                        Click to flip
                    </p>
                </div>

                {/* --- Back Side --- */}
                <div className="card-back glass flex flex-col items-center justify-center overflow-y-auto p-6">
                    {/* Image */}
                    {card.image_url && (
                        <img
                            src={card.image_url}
                            alt={card.phrase}
                            className="mb-3 h-20 w-20 rounded-xl object-cover"
                        />
                    )}
                    {card.polish_meaning?.trim() && (
                        <>
                            <p className="mb-1 text-xs font-medium uppercase tracking-widest text-warning-400">
                                Polish meaning
                            </p>
                            <p className="mb-3 text-center text-sm font-semibold text-surface-100">
                                {card.polish_meaning}
                            </p>
                        </>
                    )}
                    <p className="mb-1 text-xs font-medium uppercase tracking-widest text-accent-400">
                        Explanation
                    </p>
                    <p className="mb-3 text-center text-sm text-surface-100">
                        {card.explanation}
                    </p>
                    <p className="mb-1 text-xs font-medium uppercase tracking-widest text-success-400">
                        Example
                    </p>
                    <p className="text-center text-sm italic text-surface-200/80">
                        {card.example_sentence}
                    </p>
                </div>
            </div>

            {/* --- Floating Controls --- */}
            {showControls && (
                <button
                    onClick={(e) => { e.stopPropagation(); onDelete?.(card.id); }}
                    className="absolute top-3 right-3 z-10 rounded-full bg-surface-800/80 p-2 text-surface-200 hover:bg-danger-500 hover:text-white transition-all backdrop-blur-sm"
                    title="Delete card"
                >
                    <Trash2 className="h-4 w-4" />
                </button>
            )}
        </div>
    );
}

export default FlashCard;
