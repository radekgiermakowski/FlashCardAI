/**
 * CreateCard Page
 *
 * Form for creating new flashcards with AI-generated content.
 *
 * Features:
 *   - Custom translation override (text input)
 *   - Optional mnemonic image generation via Puter.js + FLUX.1-schnell
 *   - Single "Generate AI Card" button:
 *       1. Calls backend /api/cards/generate for text (translation + example)
 *       2. Optionally generates image via Puter.js (frontend, free, no API key)
 *       3. Shows editable preview (translation + example can be adjusted)
 *       4. Saves card via POST /api/cards/ or allows discarding
 */

import { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { createCard, generatePreview } from '../api/client';
import {
    ArrowLeft,
    Sparkles,
    Loader2,
    ImageIcon,
    CheckCircle,
    Trash2,
    Save,
} from 'lucide-react';

/**
 * Build a mnemonic prompt optimized for visual learning.
 *
 * Important: the prompt describes a SCENE, not the phrase itself.
 * This prevents the AI from just rendering the text as words
 * and instead creates a vivid, memorable illustration.
 *
 * @param {string} phrase - The English phrase to illustrate.
 * @returns {string} - Prompt for the image model.
 */
function buildMnemonicPrompt(phrase) {
    return (
        `Create a vivid, colorful illustration that visually ` +
        `represents the meaning of the English idiom "${phrase}". ` +
        `Show a creative scene or metaphor that helps someone ` +
        `remember what this phrase means. ` +
        `Use a clean, modern illustration style with bold colors. ` +
        `DO NOT include any text, words, or letters in the image. ` +
        `The image should be purely visual, like a children's ` +
        `book illustration.`
    );
}

/**
 * Generate an image using Puter.js (frontend, free API).
 *
 * Uses DALL-E 3 via puter.ai.txt2img() for high-quality
 * conceptual illustrations that actually help learning.
 *
 * @param {string} phrase - The phrase to illustrate.
 * @returns {Promise<string>} - Data URL of the generated image.
 */
async function generateImageWithPuter(phrase) {
    const prompt = buildMnemonicPrompt(phrase);

    // DALL-E 3 produces much better conceptual/educational images
    // than FLUX.1-schnell which tends to just render text
    const imgElement = await window.puter.ai.txt2img(prompt, {
        model: 'dall-e-3',
        quality: 'standard',
    });

    // The img.src is already a data URL â€” return it directly
    return imgElement.src;
}

function CreateCard() {
    const { id: setId } = useParams();
    const navigate = useNavigate();

    /* Form state */
    const [phrase, setPhrase] = useState('');
    const [customExplanation, setCustomExplanation] = useState('');
    const [useCustom, setUseCustom] = useState(false);
    const [generateImage, setGenerateImage] = useState(false);
    const [generatePolishMeaning, setGeneratePolishMeaning] = useState(false);

    /* Progress state */
    const [preview, setPreview] = useState(null);
    const [status, setStatus] = useState('idle');
    // idle | generating_text | generating_image | preview | saving | saved
    const [error, setError] = useState('');

    /**
     * Step 1: Generate AI content (text + optional image).
     * Shows a preview â€” does NOT save automatically.
     */
    const handleGenerate = async () => {
        if (!phrase.trim()) return;
        setStatus('generating_text');
        setError('');
        setPreview(null);

        try {
            /* AI text generation (Gemini) */
            const res = await generatePreview({
                phrase: phrase.trim(),
                custom_explanation: useCustom
                    ? customExplanation.trim()
                    : null,
                include_polish_meaning: generatePolishMeaning,
                generate_image: false, // Image is done in frontend
            });
            const generated = res.data;

            /* Optional image generation (Puter.js / DALL-E 3) */
            let imageUrl = '';
            if (generateImage) {
                setStatus('generating_image');
                try {
                    imageUrl = await generateImageWithPuter(phrase.trim());
                } catch (imgErr) {
                    console.warn('Image generation failed:', imgErr);
                }
            }

            /* Show preview â€” user decides Save or Delete */
            setPreview({
                ...generated,
                polish_meaning: generated.polish_meaning || '',
                image_url: imageUrl,
            });
            setStatus('preview');

        } catch (err) {
            setError(
                err.response?.data?.detail ||
                'AI generation failed. Please try again.'
            );
            setStatus('idle');
        }
    };

    /**
     * Step 2a: Save the generated card to the database.
     */
    const handleSave = async () => {
        if (!preview) return;
        const finalExplanation = preview.explanation?.trim();
        const finalExample = preview.example_sentence?.trim();
        const finalPolishMeaning = preview.polish_meaning?.trim() || '';

        if (!finalExplanation || !finalExample) {
            setError(
                'Translation and example sentence cannot be empty before saving.'
            );
            return;
        }

        setError('');
        setStatus('saving');

        try {
            await createCard({
                set_id: parseInt(setId),
                phrase: preview.phrase,
                polish_meaning: finalPolishMeaning,
                explanation: finalExplanation,
                example_sentence: finalExample,
                image_url: preview.image_url || '',
                custom_explanation: useCustom
                    ? finalExplanation
                    : null,
            });

            setStatus('saved');
            setTimeout(() => navigate(`/sets/${setId}`), 1000);
        } catch (err) {
            setError(
                err.response?.data?.detail ||
                'Failed to save card. Please try again.'
            );
            setStatus('preview');
        }
    };

    /**
     * Step 2b: Discard the generated content and go back.
     */
    const handleDiscard = () => {
        navigate(`/sets/${setId}`);
    };

    /** Edit generated preview content before saving. */
    const handlePreviewFieldChange = (field, value) => {
        setPreview((prev) =>
            prev
                ? {
                    ...prev,
                    [field]: value,
                }
                : prev
        );
    };

    /** Button label based on current status */
    const buttonLabel = {
        idle: 'Generate AI Card',
        generating_text: 'Generating text...',
        generating_image: 'Generating image...',
        preview: 'Regenerate',
        saving: 'Saving...',
        saved: 'Saved!',
    }[status];

    const isGenerating = ['generating_text', 'generating_image'].includes(status);
    const isWorking = isGenerating || ['saving', 'saved'].includes(status);

    return (
        <div className="mx-auto max-w-2xl">
            {/* Back button */}
            <button
                onClick={() => navigate(`/sets/${setId}`)}
                className="mb-6 flex items-center gap-2 text-sm text-surface-200/60 hover:text-primary-400 transition"
            >
                <ArrowLeft className="h-4 w-4" /> Back to Set
            </button>

            {/* Header */}
            <div className="mb-8">
                <h1 className="text-2xl font-bold text-surface-100">
                    Add New <span className="gradient-text">Flashcard</span>
                </h1>
                <p className="mt-1 text-sm text-surface-200/60">
                    Enter a phrase and let AI generate the content,
                    or provide your own translation. Optionally add
                    a short Polish meaning.
                </p>
            </div>

            {/* Form */}
            <div className="glass rounded-2xl p-8 space-y-6">
                {/* â”€â”€ Phrase input â”€â”€ */}
                <div>
                    <label className="mb-2 block text-sm font-semibold text-surface-200/90">
                        English Phrase *
                    </label>
                    <input
                        type="text"
                        value={phrase}
                        onChange={(e) => setPhrase(e.target.value)}
                        placeholder='e.g., "Break the ice"'
                        className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3.5 text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition text-lg"
                        id="phrase-input"
                        autoFocus
                        disabled={isWorking}
                    />
                </div>

                {/* â”€â”€ Custom translation toggle â”€â”€ */}
                <div>
                    <label className="flex items-center gap-3 cursor-pointer">
                        <div
                            onClick={() => !isWorking && setUseCustom(!useCustom)}
                            className={`relative h-6 w-11 rounded-full transition-colors ${useCustom ? 'bg-primary-500' : 'bg-surface-700'
                                }`}
                        >
                            <div
                                className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${useCustom
                                    ? 'translate-x-5.5'
                                    : 'translate-x-0.5'
                                    }`}
                            />
                        </div>
                        <span className="text-sm font-medium text-surface-200/80">
                            Provide custom translation
                        </span>
                    </label>
                </div>

                {/* â”€â”€ Custom translation input â”€â”€ */}
                {useCustom && (
                    <div className="animate-slide-up">
                        <label className="mb-2 block text-sm font-semibold text-surface-200/90">
                            Your Translation
                        </label>
                        <textarea
                            value={customExplanation}
                            onChange={(e) =>
                                setCustomExplanation(e.target.value)
                            }
                            placeholder="Enter your own translation..."
                            rows={3}
                            className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition resize-none"
                            id="custom-explanation-input"
                            disabled={isWorking}
                        />
                        <p className="mt-1 text-xs text-surface-200/50">
                            AI will only generate an example sentence.
                        </p>
                    </div>
                )}

                {/* â”€â”€ Generate image toggle â”€â”€ */}
                <div>
                    <label className="flex items-center gap-3 cursor-pointer">
                        <div
                            onClick={() =>
                                !isWorking &&
                                setGenerateImage(!generateImage)
                            }
                            className={`relative h-6 w-11 rounded-full transition-colors ${generateImage
                                ? 'bg-accent-500'
                                : 'bg-surface-700'
                                }`}
                        >
                            <div
                                className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${generateImage
                                    ? 'translate-x-5.5'
                                    : 'translate-x-0.5'
                                    }`}
                            />
                        </div>
                        <div className="flex items-center gap-2">
                            <ImageIcon className="h-4 w-4 text-surface-200/60" />
                            <span className="text-sm font-medium text-surface-200/80">
                                Generate mnemonic image
                            </span>
                        </div>
                    </label>
                    <p className="mt-1 ml-14 text-xs text-surface-200/50">
                        Creates a visual memory aid via DALL-E 3. Takes ~15 seconds.
                    </p>
                </div>
                <div>
                    <label className="flex items-center gap-3 cursor-pointer">
                        <div
                            onClick={() =>
                                !isWorking &&
                                setGeneratePolishMeaning(!generatePolishMeaning)
                            }
                            className={`relative h-6 w-11 rounded-full transition-colors ${generatePolishMeaning
                                ? 'bg-warning-500'
                                : 'bg-surface-700'
                                }`}
                            id="toggle-polish-meaning"
                        >
                            <div
                                className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${generatePolishMeaning
                                    ? 'translate-x-5.5'
                                    : 'translate-x-0.5'
                                    }`}
                            />
                        </div>
                        <span className="text-sm font-medium text-surface-200/80">
                            Generate short Polish meaning
                        </span>
                    </label>
                    <p className="mt-1 ml-14 text-xs text-surface-200/50">
                        Adds concise Polish translation saved on the card.
                    </p>
                </div>

                {/* Error message */}
                {error && (
                    <div className="rounded-xl bg-danger-500/10 border border-danger-500/20 px-4 py-3 text-sm text-danger-400 animate-fade-in">
                        {error}
                    </div>
                )}

                {/* â”€â”€ Generate button â”€â”€ */}
                <div className="pt-2">
                    <button
                        onClick={handleGenerate}
                        disabled={
                            !phrase.trim() || isGenerating || status === 'saving' || status === 'saved'
                        }
                        className={`w-full flex items-center justify-center gap-2.5 rounded-xl px-6 py-4 text-sm font-semibold transition ${'bg-gradient-to-r from-primary-500 to-primary-600 text-white shadow-lg shadow-primary-500/25 hover:shadow-primary-500/40 disabled:opacity-40 disabled:cursor-not-allowed'
                            }`}
                        id="generate-card-btn"
                    >
                        {isGenerating ? (
                            <Loader2 className="h-5 w-5 animate-spin" />
                        ) : (
                            <Sparkles className="h-5 w-5" />
                        )}
                        {buttonLabel}
                    </button>

                    {isGenerating && (
                        <p className="mt-3 text-center text-xs text-surface-200/50 animate-pulse">
                            {status === 'generating_text'
                                ? 'AI is generating translation & example...'
                                : 'DALL-E 3 is creating your mnemonic image...'}
                        </p>
                    )}
                </div>
            </div>

            {/* â”€â”€ AI Preview (shown after generation) â”€â”€ */}
            {preview && (
                <div className="mt-8 glass rounded-2xl p-8 animate-slide-up">
                    <h3 className="mb-6 flex items-center gap-2 text-lg font-semibold text-surface-100">
                        <Sparkles className="h-5 w-5 text-primary-400" />
                        {status === 'saved'
                            ? 'Card Saved!'
                            : 'Review Generated Content'}
                    </h3>
                    {status !== 'saved' && (
                        <p className="mb-4 text-xs text-surface-200/60">
                            You can edit Translation, Polish meaning and Example
                            Sentence before saving.
                        </p>
                    )}

                    <div className="space-y-5">
                        {/* Phrase */}
                        <div>
                            <p className="text-xs font-medium uppercase tracking-widest text-surface-200/50 mb-1">
                                Phrase
                            </p>
                            <p className="text-lg font-semibold text-surface-100">
                                {preview.phrase}
                            </p>
                        </div>

                        {/* Explanation / Translation */}
                        <div>
                            <p className="text-xs font-medium uppercase tracking-widest text-accent-400 mb-1">
                                Translation
                            </p>
                            <textarea
                                value={preview.explanation}
                                onChange={(e) =>
                                    handlePreviewFieldChange(
                                        'explanation',
                                        e.target.value
                                    )
                                }
                                rows={3}
                                disabled={status === 'saving' || status === 'saved'}
                                className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition resize-none disabled:opacity-70"
                                id="preview-explanation-input"
                            />
                        </div>

                        {(generatePolishMeaning ||
                            !!preview.polish_meaning?.trim()) && (
                                <div>
                                    <p className="text-xs font-medium uppercase tracking-widest text-warning-400 mb-1">
                                        Polish meaning
                                    </p>
                                    <textarea
                                        value={preview.polish_meaning || ''}
                                        onChange={(e) =>
                                            handlePreviewFieldChange(
                                                'polish_meaning',
                                                e.target.value
                                            )
                                        }
                                        rows={2}
                                        disabled={status === 'saving' || status === 'saved'}
                                        className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition resize-none disabled:opacity-70"
                                        id="preview-polish-meaning-input"
                                        placeholder="Short Polish meaning..."
                                    />
                                </div>
                            )}

                        {/* Example */}
                        <div>
                            <p className="text-xs font-medium uppercase tracking-widest text-success-400 mb-1">
                                Example Sentence
                            </p>
                            <textarea
                                value={preview.example_sentence}
                                onChange={(e) =>
                                    handlePreviewFieldChange(
                                        'example_sentence',
                                        e.target.value
                                    )
                                }
                                rows={4}
                                disabled={status === 'saving' || status === 'saved'}
                                className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition resize-none disabled:opacity-70"
                                id="preview-example-input"
                            />
                        </div>

                        {/* Image (only shown if generated) */}
                        {preview.image_url ? (
                            <div>
                                <p className="text-xs font-medium uppercase tracking-widest text-warning-400 mb-2">
                                    Mnemonic Image
                                </p>
                                <img
                                    src={preview.image_url}
                                    alt={preview.phrase}
                                    className="h-48 w-48 rounded-xl object-cover border border-surface-700"
                                />
                            </div>
                        ) : null}
                    </div>

                    {/* â”€â”€ Save / Delete action buttons â”€â”€ */}
                    {(status === 'preview' || status === 'saving') && (
                        <div className="mt-8 flex gap-4">
                            {/* Save button */}
                            <button
                                onClick={handleSave}
                                disabled={status === 'saving'}
                                className="flex-1 flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-success-500 to-success-600 px-6 py-3.5 text-sm font-semibold text-white shadow-lg shadow-success-500/25 hover:shadow-success-500/40 transition disabled:opacity-50 disabled:cursor-not-allowed"
                                id="save-card-btn"
                            >
                                {status === 'saving' ? (
                                    <Loader2 className="h-5 w-5 animate-spin" />
                                ) : (
                                    <Save className="h-5 w-5" />
                                )}
                                {status === 'saving' ? 'Saving...' : 'Save Card'}
                            </button>

                            {/* Delete / Discard button */}
                            <button
                                onClick={handleDiscard}
                                disabled={status === 'saving'}
                                className="flex-1 flex items-center justify-center gap-2 rounded-xl border border-danger-500/30 bg-danger-500/10 px-6 py-3.5 text-sm font-semibold text-danger-400 hover:bg-danger-500/20 transition disabled:opacity-50 disabled:cursor-not-allowed"
                                id="discard-card-btn"
                            >
                                <Trash2 className="h-5 w-5" />
                                Delete
                            </button>
                        </div>
                    )}

                    {/* Saved confirmation */}
                    {status === 'saved' && (
                        <div className="mt-6 flex items-center justify-center gap-2 text-success-400 animate-fade-in">
                            <CheckCircle className="h-5 w-5" />
                            <span className="text-sm font-medium">Card saved! Redirecting...</span>
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}

export default CreateCard;

