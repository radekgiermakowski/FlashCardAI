/**
 * LearnSetup Page
 *
 * Mode selection screen before starting a learning session.
 * User chooses between Leitner System or Random Loop.
 */

import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
    getLeitnerSchedule,
    getSetLearningProgress,
    getQuizConfig,
    startQuizSession,
    startSession,
} from '../api/client';
import {
    ArrowLeft,
    Brain,
    Shuffle,
    ListChecks,
    ArrowRight,
    Loader2,
} from 'lucide-react';

/** Learning mode options with descriptions */
const MODES = [
    {
        key: 'leitner',
        name: 'Leitner System',
        icon: Brain,
        color: 'from-primary-500 to-primary-700',
        shadowColor: 'shadow-primary-500/20',
        description:
            'Spaced repetition based on boxes. Correct answers move cards up; incorrect sends them back. Cards are scheduled for review at increasing intervals.',
        features: [
            'Smart scheduling based on performance',
            'Cards in 5 progressive boxes',
            'Long-term memory optimization',
        ],
    },
    {
        key: 'random_loop',
        name: 'Random Loop',
        icon: Shuffle,
        color: 'from-accent-500 to-accent-600',
        shadowColor: 'shadow-accent-500/20',
        description:
            'Cards are shuffled randomly. Failed cards are collected and repeated in a new round until you get them all right. Includes scoring.',
        features: [
            'Randomized card order',
            'Failed cards repeat until mastered',
            'Session scoring system',
        ],
    },
    {
        key: 'mixed_quiz',
        name: 'Mixed Quiz',
        icon: ListChecks,
        color: 'from-warning-500 to-warning-400',
        shadowColor: 'shadow-warning-500/20',
        description:
            'AI generates mixed question types in English only. You get immediate feedback, points, and a repeat list at the end.',
        features: [
            'Set question count before start',
            'Immediate feedback after each answer',
            'End summary with words to repeat',
        ],
    },
];

function LearnSetup() {
    const { id: setId } = useParams();
    const navigate = useNavigate();
    const [selectedMode, setSelectedMode] = useState(null);
    const [maxNewCards, setMaxNewCards] = useState(10);
    const [activeRecall, setActiveRecall] = useState(true);
    const [quizConfig, setQuizConfig] = useState(null);
    const [quizQuestionCount, setQuizQuestionCount] = useState(10);
    const [quizConfigLoading, setQuizConfigLoading] = useState(false);
    const [quizConfigError, setQuizConfigError] = useState('');
    const [leitnerSchedule, setLeitnerSchedule] = useState(null);
    const [scheduleLoading, setScheduleLoading] = useState(false);
    const [scheduleError, setScheduleError] = useState('');
    const [starting, setStarting] = useState(false);
    const [error, setError] = useState('');
    const [subsetSize, setSubsetSize] = useState(30);
    const [resetRandomProgress, setResetRandomProgress] = useState(false);
    const [randomProgress, setRandomProgress] = useState(null);
    const [randomProgressLoading, setRandomProgressLoading] = useState(false);
    const [randomProgressError, setRandomProgressError] = useState('');

    const formatScheduleDate = (value, fallback) => {
        if (!value) return fallback;
        const hasTimezone = /[zZ]|[+-]\d{2}:\d{2}$/.test(value);
        const date = new Date(hasTimezone ? value : `${value}Z`);
        if (Number.isNaN(date.getTime())) return fallback;
        return date.toLocaleString();
    };

    useEffect(() => {
        if (selectedMode !== 'leitner') return;

        let cancelled = false;
        const fetchSchedule = async () => {
            setScheduleLoading(true);
            setScheduleError('');
            try {
                const res = await getLeitnerSchedule(parseInt(setId, 10));
                if (!cancelled) {
                    setLeitnerSchedule(res.data);
                }
            } catch (err) {
                if (!cancelled) {
                    setScheduleError(
                        err.response?.data?.detail ||
                            'Failed to load Leitner schedule.'
                    );
                }
            } finally {
                if (!cancelled) {
                    setScheduleLoading(false);
                }
            }
        };

        fetchSchedule();
        return () => {
            cancelled = true;
        };
    }, [selectedMode, setId]);

    useEffect(() => {
        if (selectedMode !== 'mixed_quiz') return;

        let cancelled = false;
        const fetchQuizConfig = async () => {
            setQuizConfigLoading(true);
            setQuizConfigError('');
            try {
                const res = await getQuizConfig();
                if (!cancelled) {
                    const max = res.data.max_question_count || 30;
                    const fallbackDefault = Math.min(10, max);
                    const defaultCount =
                        res.data.default_question_count || fallbackDefault;
                    setQuizConfig(res.data);
                    setQuizQuestionCount(
                        Math.max(1, Math.min(max, parseInt(defaultCount, 10)))
                    );
                }
            } catch (err) {
                if (!cancelled) {
                    setQuizConfigError(
                        err.response?.data?.detail ||
                            'Failed to load quiz configuration.'
                    );
                }
            } finally {
                if (!cancelled) {
                    setQuizConfigLoading(false);
                }
            }
        };

        fetchQuizConfig();
        return () => {
            cancelled = true;
        };
    }, [selectedMode]);

    useEffect(() => {
        if (selectedMode !== 'random_loop') return;

        let cancelled = false;
        const fetchProgress = async () => {
            setRandomProgressLoading(true);
            setRandomProgressError('');
            try {
                const res = await getSetLearningProgress(
                    parseInt(setId, 10),
                    'random_loop'
                );
                if (!cancelled) {
                    setRandomProgress(res.data || null);
                    if (res.data?.subset_size) {
                        setSubsetSize(
                            Math.max(
                                1,
                                Math.min(200, parseInt(res.data.subset_size, 10))
                            )
                        );
                    }
                }
            } catch (err) {
                if (!cancelled) {
                    setRandomProgressError(
                        err.response?.data?.detail ||
                            'Failed to load Random Loop progress.'
                    );
                }
            } finally {
                if (!cancelled) {
                    setRandomProgressLoading(false);
                }
            }
        };

        fetchProgress();
        return () => {
            cancelled = true;
        };
    }, [selectedMode, setId]);

    const handleStart = async () => {
        if (!selectedMode) return;
        setStarting(true);
        setError('');

        try {
            if (selectedMode === 'mixed_quiz') {
                const max = quizConfig?.max_question_count || 30;
                const count = Math.max(
                    1,
                    Math.min(max, parseInt(quizQuestionCount || 1, 10))
                );
                const res = await startQuizSession({
                    set_id: parseInt(setId, 10),
                    question_count: count,
                    apply_to_leitner: true,
                });
                navigate(`/quiz/${res.data.session_id}`, {
                    state: {
                        setId: parseInt(setId, 10),
                        totalQuestions: res.data.total_questions,
                        firstQuestion: res.data.current_question,
                        maxPoints: res.data.max_points,
                        applyToLeitner: true,
                    },
                });
            } else {
                const isRandomLoop = selectedMode === 'random_loop';
                const res = await startSession({
                    set_id: parseInt(setId, 10),
                    mode: selectedMode,
                    max_new_cards:
                        selectedMode === 'leitner' ? maxNewCards : undefined,
                    subset_size: isRandomLoop ? subsetSize : undefined,
                    resume_if_exists: isRandomLoop ? true : undefined,
                    reset_progress: isRandomLoop ? resetRandomProgress : undefined,
                });
                navigate(`/learn/${res.data.session_id}`, {
                    state: {
                        setId: parseInt(setId, 10),
                        mode: res.data.mode,
                        activeRecall:
                            selectedMode === 'leitner' ? activeRecall : false,
                        totalCards: res.data.total_cards,
                        firstCard: res.data.first_card,
                        progressId: res.data.progress_id || null,
                        resumed: !!res.data.resumed,
                        awaitingNextSubset: !!res.data.awaiting_next_subset,
                        cardsTotal: res.data.cards_total || 0,
                        cardsMasteredTotal: res.data.cards_mastered_total || 0,
                        cardsRemainingTotal: res.data.cards_remaining_total || 0,
                        currentSubsetIndex: res.data.current_subset_index || 0,
                        subsetCardsTotal: res.data.subset_cards_total || 0,
                        subsetCardsMastered: res.data.subset_cards_mastered || 0,
                        subsetCardsRemaining: res.data.subset_cards_remaining || 0,
                        subsetSize: res.data.subset_size || subsetSize,
                    },
                });
            }
        } catch (err) {
            setError(
                err.response?.data?.detail || 'Failed to start session.'
            );
            setStarting(false);
        }
    };

    return (
        <div className="mx-auto max-w-3xl">
            {/* Back button */}
            <button
                onClick={() => navigate(`/sets/${setId}`)}
                className="mb-6 flex items-center gap-2 text-sm text-surface-200/60 hover:text-primary-400 transition"
            >
                <ArrowLeft className="h-4 w-4" /> Back to Set
            </button>

            {/* Header */}
            <div className="mb-10 text-center">
                <h1 className="text-3xl font-bold text-surface-100">
                    Choose Your <span className="gradient-text">Learning Mode</span>
                </h1>
                <p className="mt-2 text-surface-200/60">
                    Select a study method that works best for you
                </p>
            </div>

            {/* Mode cards */}
            <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-3">
                {MODES.map((mode) => {
                    const Icon = mode.icon;
                    const isSelected = selectedMode === mode.key;

                    return (
                        <button
                            key={mode.key}
                            onClick={() => setSelectedMode(mode.key)}
                            className={`group relative rounded-2xl p-8 text-left transition-all duration-300 ${isSelected
                                    ? `glass border-2 border-primary-400/50 shadow-xl ${mode.shadowColor}`
                                    : 'glass glass-hover'
                                }`}
                            id={`mode-${mode.key}`}
                        >
                            {/* Selected indicator */}
                            {isSelected && (
                                <div className="absolute -right-2 -top-2 flex h-7 w-7 items-center justify-center rounded-full bg-primary-500 animate-bounce-in">
                                    <ArrowRight className="h-3.5 w-3.5 text-white" />
                                </div>
                            )}

                            {/* Icon */}
                            <div
                                className={`mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br ${mode.color}`}
                            >
                                <Icon className="h-7 w-7 text-white" />
                            </div>

                            {/* Info */}
                            <h3 className="mb-2 text-xl font-bold text-surface-100">
                                {mode.name}
                            </h3>
                            <p className="mb-4 text-sm leading-relaxed text-surface-200/60">
                                {mode.description}
                            </p>

                            {/* Features */}
                            <ul className="space-y-2">
                                {mode.features.map((f, i) => (
                                    <li
                                        key={i}
                                        className="flex items-center gap-2 text-sm text-surface-200/70"
                                    >
                                        <div className="h-1.5 w-1.5 rounded-full bg-primary-400" />
                                        {f}
                                    </li>
                                ))}
                            </ul>
                        </button>
                    );
                })}
            </div>

            {/* Error */}
            {error && (
                <div className="mt-6 rounded-xl bg-danger-500/10 border border-danger-500/20 px-4 py-3 text-sm text-danger-400 animate-fade-in text-center">
                    {error}
                </div>
            )}

            {/* Leitner+ options */}
            {selectedMode === 'leitner' && (
                <div className="mt-8 glass rounded-2xl p-6 animate-slide-up">
                    <h3 className="text-sm font-semibold text-surface-100">
                        Leitner+ Options
                    </h3>
                    <p className="mt-1 text-xs text-surface-200/60">
                        Tune session intensity for faster learning.
                    </p>

                    <div className="mt-4">
                        <label className="mb-2 block text-xs font-medium uppercase tracking-wider text-surface-200/60">
                            Max New Cards Per Session
                        </label>
                        <input
                            type="number"
                            min={1}
                            max={50}
                            value={maxNewCards}
                            onChange={(e) =>
                                setMaxNewCards(
                                    Math.max(
                                        1,
                                        Math.min(
                                            50,
                                            parseInt(e.target.value || '10', 10)
                                        )
                                    )
                                )
                            }
                            className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition"
                            id="leitner-max-new-input"
                        />
                    </div>

                    <div className="mt-4">
                        <label className="flex items-center gap-3 cursor-pointer">
                            <div
                                onClick={() => setActiveRecall(!activeRecall)}
                                className={`relative h-6 w-11 rounded-full transition-colors ${activeRecall
                                    ? 'bg-primary-500'
                                    : 'bg-surface-700'
                                    }`}
                            >
                                <div
                                    className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${activeRecall
                                        ? 'translate-x-5.5'
                                        : 'translate-x-0.5'
                                        }`}
                                />
                            </div>
                            <span className="text-sm font-medium text-surface-200/80">
                                Active Recall (type answer before reveal)
                            </span>
                        </label>
                    </div>

                    <div className="mt-5 grid grid-cols-1 gap-3 md:grid-cols-2">
                        <div className="rounded-xl border border-surface-700 bg-surface-900/60 p-4">
                            <p className="text-xs uppercase tracking-wider text-surface-200/50">
                                Last Study Date
                            </p>
                            <p
                                className="mt-1 text-sm font-medium text-surface-100"
                                id="leitner-last-study-date"
                            >
                                {scheduleLoading
                                    ? 'Loading...'
                                    : formatScheduleDate(
                                          leitnerSchedule?.last_studied_at,
                                          'No completed Leitner session yet'
                                      )}
                            </p>
                        </div>

                        <div className="rounded-xl border border-surface-700 bg-surface-900/60 p-4">
                            <p className="text-xs uppercase tracking-wider text-surface-200/50">
                                Next Recommended Review
                            </p>
                            <p
                                className="mt-1 text-sm font-medium text-surface-100"
                                id="leitner-next-review-date"
                            >
                                {scheduleLoading
                                    ? 'Loading...'
                                    : formatScheduleDate(
                                          leitnerSchedule?.next_recommended_at,
                                          'No recommendation yet'
                                      )}
                            </p>
                        </div>
                    </div>

                    {scheduleError && (
                        <p className="mt-3 text-xs text-danger-400">
                            {scheduleError}
                        </p>
                    )}
                </div>
            )}

            {/* Mixed Quiz options */}
            {selectedMode === 'mixed_quiz' && (
                <div className="mt-8 glass rounded-2xl p-6 animate-slide-up">
                    <h3 className="text-sm font-semibold text-surface-100">
                        Mixed Quiz Options
                    </h3>
                    <p className="mt-1 text-xs text-surface-200/60">
                        Select the number of quiz questions. Max limit is
                        enforced by backend configuration.
                    </p>

                    <div className="mt-4">
                        <label className="mb-2 block text-xs font-medium uppercase tracking-wider text-surface-200/60">
                            Question Count
                        </label>
                        <input
                            type="number"
                            min={1}
                            max={quizConfig?.max_question_count || 30}
                            value={quizQuestionCount}
                            onChange={(e) => {
                                const max = quizConfig?.max_question_count || 30;
                                setQuizQuestionCount(
                                    Math.max(
                                        1,
                                        Math.min(
                                            max,
                                            parseInt(e.target.value || '1', 10)
                                        )
                                    )
                                );
                            }}
                            className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition"
                            id="mixed-quiz-question-count-input"
                        />
                        <p
                            className="mt-2 text-xs text-surface-200/60"
                            id="mixed-quiz-question-count-limit"
                        >
                            {quizConfigLoading
                                ? 'Loading max limit...'
                                : `Maximum question count: ${
                                      quizConfig?.max_question_count || 30
                                  }`}
                        </p>
                    </div>

                    <div className="mt-4 rounded-xl border border-surface-700 bg-surface-900/60 p-4">
                        <p className="text-xs uppercase tracking-wider text-surface-200/50">
                            Leitner Update
                        </p>
                        <p
                            className="mt-1 text-sm font-medium text-surface-100"
                            id="mixed-quiz-leitner-impact"
                        >
                            Enabled (quiz answers update Leitner statistics)
                        </p>
                    </div>

                    {quizConfigError && (
                        <p className="mt-3 text-xs text-danger-400">
                            {quizConfigError}
                        </p>
                    )}
                </div>
            )}

            {/* Random Loop 2.0 options */}
            {selectedMode === 'random_loop' && (
                <div className="mt-8 glass rounded-2xl p-6 animate-slide-up">
                    <h3 className="text-sm font-semibold text-surface-100">
                        Random Loop 2.0
                    </h3>
                    <p className="mt-1 text-xs text-surface-200/60">
                        Study large sets in subsets and resume progress anytime.
                    </p>

                    <div className="mt-4">
                        <label className="mb-2 block text-xs font-medium uppercase tracking-wider text-surface-200/60">
                            Subset Size
                        </label>
                        <input
                            type="number"
                            min={1}
                            max={200}
                            value={subsetSize}
                            onChange={(e) =>
                                setSubsetSize(
                                    Math.max(
                                        1,
                                        Math.min(
                                            200,
                                            parseInt(e.target.value || '30', 10)
                                        )
                                    )
                                )
                            }
                            className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition"
                            id="random-loop-subset-size-input"
                        />
                    </div>

                    <div className="mt-4 rounded-xl border border-surface-700 bg-surface-900/60 p-4">
                        <label
                            htmlFor="reset-random-progress-checkbox"
                            className="flex cursor-pointer items-center gap-3"
                        >
                            <input
                                id="reset-random-progress-checkbox"
                                type="checkbox"
                                checked={resetRandomProgress}
                                onChange={(e) =>
                                    setResetRandomProgress(e.target.checked)
                                }
                                className="h-4 w-4 rounded border-surface-600 bg-surface-800 text-danger-500 focus:ring-danger-500"
                            />
                            <span className="text-sm text-surface-200/80">
                                Start from scratch (reset saved progress)
                            </span>
                        </label>
                    </div>

                    <div className="mt-5 rounded-xl border border-surface-700 bg-surface-900/60 p-4">
                        <p className="text-xs uppercase tracking-wider text-surface-200/50">
                            Saved Progress
                        </p>
                        {randomProgressLoading ? (
                            <p className="mt-1 text-sm text-surface-200/70">
                                Loading...
                            </p>
                        ) : randomProgress ? (
                            <div className="mt-1 text-sm text-surface-100">
                                <p id="random-loop-progress-line-1">
                                    Subset {randomProgress.current_subset_index || 0}
                                </p>
                                <p
                                    className="text-surface-200/70"
                                    id="random-loop-progress-line-2"
                                >
                                    Mastered {randomProgress.cards_mastered_total || 0}/
                                    {randomProgress.cards_total || 0}
                                </p>
                                {randomProgress.awaiting_next_subset && (
                                    <p className="mt-1 text-xs text-warning-400">
                                        Ready for next subset
                                    </p>
                                )}
                            </div>
                        ) : (
                            <p className="mt-1 text-sm text-surface-200/70">
                                No saved progress yet.
                            </p>
                        )}
                        {randomProgressError && (
                            <p className="mt-2 text-xs text-danger-400">
                                {randomProgressError}
                            </p>
                        )}
                    </div>
                </div>
            )}

            {/* Start button */}
            <div className="mt-10 flex justify-center">
                <button
                    onClick={handleStart}
                    disabled={!selectedMode || starting}
                    className="flex items-center gap-3 rounded-2xl bg-gradient-to-r from-primary-500 to-accent-500 px-10 py-4 text-lg font-bold text-white shadow-xl shadow-primary-500/30 hover:shadow-primary-500/50 hover:scale-105 disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:scale-100 transition-all active:scale-95"
                    id="start-session-btn"
                >
                    {starting ? (
                        <Loader2 className="h-5 w-5 animate-spin" />
                    ) : (
                        <ArrowRight className="h-5 w-5" />
                    )}
                    {starting
                        ? 'Starting...'
                        : selectedMode === 'mixed_quiz'
                          ? 'Start Quiz'
                          : 'Start Session'}
                </button>
            </div>
        </div>
    );
}

export default LearnSetup;
