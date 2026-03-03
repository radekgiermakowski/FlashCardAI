/**
 * LearnSession Page
 *
 * Supports:
 *  - Leitner session flow
 *  - Random Loop 2.0 persistent flow (resume + subsets)
 */

import { useState, useEffect, useCallback } from 'react';
import { useParams, useLocation, useNavigate } from 'react-router-dom';
import {
    activateNextSubset,
    getLearningSessionState,
    getPendingCards,
    getSessionResults,
    startSession,
    submitAnswer,
} from '../api/client';
import {
    Check,
    X,
    RotateCcw,
    ArrowLeft,
    Target,
    CircleAlert,
    CircleGauge,
    CircleCheck,
    Search,
    Loader2,
} from 'lucide-react';

const toProgressMeta = (data, fallbackTotal = 0) => ({
    progressId: data?.progress_id ?? data?.progressId ?? null,
    cardsTotal: data?.cards_total ?? data?.cardsTotal ?? fallbackTotal ?? 0,
    cardsMasteredTotal:
        data?.cards_mastered_total ?? data?.cardsMasteredTotal ?? 0,
    cardsRemainingTotal:
        data?.cards_remaining_total ?? data?.cardsRemainingTotal ?? 0,
    currentSubsetIndex:
        data?.current_subset_index ?? data?.currentSubsetIndex ?? 0,
    subsetCardsTotal: data?.subset_cards_total ?? data?.subsetCardsTotal ?? 0,
    subsetCardsMastered:
        data?.subset_cards_mastered ?? data?.subsetCardsMastered ?? 0,
    subsetCardsRemaining:
        data?.subset_cards_remaining ?? data?.subsetCardsRemaining ?? 0,
    subsetSize: data?.subset_size ?? data?.subsetSize ?? 30,
});

const clampSubsetSize = (value, fallback = 30) => {
    const parsed = Number.parseInt(value, 10);
    if (Number.isNaN(parsed)) return fallback;
    return Math.max(1, Math.min(200, parsed));
};

function LearnSession() {
    const { sessionId } = useParams();
    const location = useLocation();
    const navigate = useNavigate();

    const {
        setId: navSetId,
        mode: navMode,
        activeRecall = true,
        totalCards: navTotalCards = 0,
        firstCard = null,
    } = location.state || {};

    const [resolvedSetId, setResolvedSetId] = useState(navSetId || null);
    const [resolvedMode, setResolvedMode] = useState(navMode || null);
    const isLeitnerMode = resolvedMode === 'leitner';
    const isRandomLoopMode = resolvedMode === 'random_loop';
    const useActiveRecall = isLeitnerMode && activeRecall;

    const [currentCard, setCurrentCard] = useState(firstCard || null);
    const [flipped, setFlipped] = useState(false);
    const [attemptText, setAttemptText] = useState('');
    const [correct, setCorrect] = useState(0);
    const [incorrect, setIncorrect] = useState(0);
    const [cardsAnswered, setCardsAnswered] = useState(0);
    const [cardsRemaining, setCardsRemaining] = useState(
        Math.max(navTotalCards - 1, 0)
    );
    const [sessionComplete, setSessionComplete] = useState(false);
    const [results, setResults] = useState(null);
    const [answering, setAnswering] = useState(false);
    const [incorrectCardIds, setIncorrectCardIds] = useState([]);
    const [restarting, setRestarting] = useState(false);
    const [restartError, setRestartError] = useState('');
    const [hydrationError, setHydrationError] = useState('');

    const [progressMeta, setProgressMeta] = useState(
        toProgressMeta(location.state || {}, navTotalCards)
    );
    const [awaitingNextSubset, setAwaitingNextSubset] = useState(
        !!location.state?.awaitingNextSubset
    );
    const [subsetTransitioning, setSubsetTransitioning] = useState(false);
    const [nextSubsetSize, setNextSubsetSize] = useState(
        clampSubsetSize(location.state?.subsetSize ?? 30, 30)
    );

    const [pickerOpen, setPickerOpen] = useState(false);
    const [pendingCards, setPendingCards] = useState([]);
    const [pendingTotal, setPendingTotal] = useState(0);
    const [pendingOffset, setPendingOffset] = useState(0);
    const [pendingLimit] = useState(20);
    const [pendingQuery, setPendingQuery] = useState('');
    const [pendingLoading, setPendingLoading] = useState(false);
    const [pendingError, setPendingError] = useState('');
    const [selectedPendingIds, setSelectedPendingIds] = useState([]);

    const applyStatePayload = useCallback(
        (data) => {
            setResolvedSetId((prev) => data.set_id ?? prev);
            setResolvedMode((prev) => data.mode ?? prev);
            setCurrentCard(data.current_card || null);
            setCorrect(data.total_correct || 0);
            setIncorrect(data.total_incorrect || 0);
            setProgressMeta((prev) => ({
                ...prev,
                ...toProgressMeta(data, prev.cardsTotal || navTotalCards),
            }));
            setCardsRemaining(
                Math.max(data.subset_cards_remaining ?? cardsRemaining, 0)
            );
            setAwaitingNextSubset(!!data.awaiting_next_subset);
            setSessionComplete(!!data.session_complete);
        },
        [cardsRemaining, navTotalCards]
    );

    const fetchState = useCallback(async () => {
        try {
            const res = await getLearningSessionState(sessionId);
            applyStatePayload(res.data);
            setHydrationError('');
            if (res.data.session_complete) {
                const resultRes = await getSessionResults(sessionId);
                setResults(resultRes.data);
            }
        } catch (err) {
            setHydrationError(
                err.response?.data?.detail || 'Failed to restore session state.'
            );
        }
    }, [applyStatePayload, sessionId]);

    useEffect(() => {
        if (!resolvedMode || isRandomLoopMode) {
            fetchState();
        }
    }, [fetchState, isRandomLoopMode, resolvedMode]);

    const fetchPending = useCallback(
        async (nextOffset = 0, nextQuery = pendingQuery) => {
            setPendingLoading(true);
            setPendingError('');
            try {
                const res = await getPendingCards(sessionId, {
                    query: nextQuery,
                    offset: nextOffset,
                    limit: pendingLimit,
                });
                setPendingCards(res.data.items || []);
                setPendingTotal(res.data.total || 0);
                setPendingOffset(res.data.offset || 0);
            } catch (err) {
                setPendingError(
                    err.response?.data?.detail ||
                        'Failed to load pending cards.'
                );
            } finally {
                setPendingLoading(false);
            }
        },
        [pendingLimit, pendingQuery, sessionId]
    );

    const handleAnswer = useCallback(
        async (answerValue) => {
            if (!currentCard || answering) return;
            setAnswering(true);

            try {
                const payload = isLeitnerMode
                    ? { card_id: currentCard.id, rating: answerValue }
                    : { card_id: currentCard.id, correct: !!answerValue };

                const res = await submitAnswer(sessionId, payload);
                const data = res.data;

                setCorrect(data.total_correct || 0);
                setIncorrect(data.total_incorrect || 0);
                setCardsRemaining(data.cards_remaining || 0);
                setCardsAnswered((c) => c + 1);

                if (isLeitnerMode && data.rating === 'again') {
                    setIncorrectCardIds((ids) =>
                        ids.includes(currentCard.id)
                            ? ids
                            : [...ids, currentCard.id]
                    );
                }

                if (isRandomLoopMode) {
                    setProgressMeta((prev) => ({
                        ...prev,
                        ...toProgressMeta(data, prev.cardsTotal || navTotalCards),
                    }));
                    setAwaitingNextSubset(!!data.awaiting_next_subset);
                }

                if (data.session_complete) {
                    setSessionComplete(true);
                    const resultRes = await getSessionResults(sessionId);
                    setResults(resultRes.data);
                } else {
                    setCurrentCard(data.next_card || null);
                    setFlipped(false);
                    setAttemptText('');
                }
            } catch (err) {
                console.error('Failed to submit answer:', err);
            } finally {
                setAnswering(false);
            }
        },
        [
            answering,
            currentCard,
            isLeitnerMode,
            isRandomLoopMode,
            navTotalCards,
            sessionId,
        ]
    );

    const handleReveal = () => {
        if (answering || !currentCard) return;
        setFlipped(true);
    };

    const handleRetryDontKnow = useCallback(async () => {
        if (!resolvedSetId || incorrectCardIds.length === 0 || restarting) return;
        setRestarting(true);
        setRestartError('');

        try {
            const res = await startSession({
                set_id: parseInt(resolvedSetId, 10),
                mode: 'leitner',
                card_ids: incorrectCardIds,
                max_new_cards: 10,
            });
            navigate(`/learn/${res.data.session_id}`, {
                state: {
                    setId: parseInt(resolvedSetId, 10),
                    mode: res.data.mode,
                    activeRecall: useActiveRecall,
                    totalCards: res.data.total_cards,
                    firstCard: res.data.first_card,
                },
            });
        } catch (err) {
            setRestartError(
                err.response?.data?.detail ||
                    'Failed to restart session for unknown cards.'
            );
            setRestarting(false);
        }
    }, [
        incorrectCardIds,
        navigate,
        resolvedSetId,
        restarting,
        useActiveRecall,
    ]);

    const handleAutoNextSubset = useCallback(async () => {
        if (subsetTransitioning) return;
        setSubsetTransitioning(true);
        try {
            const res = await activateNextSubset(sessionId, {
                subset_size: nextSubsetSize,
            });
            applyStatePayload(res.data);
            setFlipped(false);
            setAttemptText('');
        } catch (err) {
            setHydrationError(
                err.response?.data?.detail || 'Failed to activate next subset.'
            );
        } finally {
            setSubsetTransitioning(false);
        }
    }, [applyStatePayload, nextSubsetSize, sessionId, subsetTransitioning]);

    const handleOpenManualPicker = useCallback(async () => {
        setPickerOpen(true);
        setSelectedPendingIds([]);
        await fetchPending(0, pendingQuery);
    }, [fetchPending, pendingQuery]);

    const handleManualNextSubset = useCallback(async () => {
        if (subsetTransitioning || selectedPendingIds.length === 0) return;
        setSubsetTransitioning(true);
        try {
            const res = await activateNextSubset(sessionId, {
                card_ids: selectedPendingIds,
                subset_size: nextSubsetSize,
            });
            setPickerOpen(false);
            setSelectedPendingIds([]);
            applyStatePayload(res.data);
            setFlipped(false);
            setAttemptText('');
        } catch (err) {
            setPendingError(
                err.response?.data?.detail || 'Failed to start manual subset.'
            );
        } finally {
            setSubsetTransitioning(false);
        }
    }, [
        applyStatePayload,
        nextSubsetSize,
        selectedPendingIds,
        sessionId,
        subsetTransitioning,
    ]);

    const togglePendingSelection = (cardId) => {
        setSelectedPendingIds((prev) => {
            if (prev.includes(cardId)) {
                return prev.filter((id) => id !== cardId);
            }
            if (prev.length >= nextSubsetSize) {
                return prev;
            }
            return [...prev, cardId];
        });
    };

    useEffect(() => {
        if (!awaitingNextSubset) return;
        setNextSubsetSize(clampSubsetSize(progressMeta.subsetSize, 30));
    }, [awaitingNextSubset, progressMeta.subsetSize]);

    useEffect(() => {
        setSelectedPendingIds((prev) => prev.slice(0, nextSubsetSize));
    }, [nextSubsetSize]);

    useEffect(() => {
        const isTypingInInput = (target) => {
            if (!(target instanceof HTMLElement)) return false;
            const tag = target.tagName;
            return (
                tag === 'INPUT' ||
                tag === 'TEXTAREA' ||
                target.isContentEditable
            );
        };

        const handleKeyDown = (e) => {
            if (sessionComplete || awaitingNextSubset || !currentCard) return;
            if (isTypingInInput(e.target)) return;

            if (!flipped) {
                if (e.key === ' ' || e.key === 'Enter') {
                    e.preventDefault();
                    handleReveal();
                }
                return;
            }

            if (isLeitnerMode) {
                if (e.key === '1') handleAnswer('again');
                else if (e.key === '2') handleAnswer('hard');
                else if (e.key === '3') handleAnswer('good');
                else if (e.key === '4') handleAnswer('easy');
            } else {
                if (e.key === 'ArrowRight' || e.key === '1') {
                    handleAnswer(true);
                } else if (e.key === 'ArrowLeft' || e.key === '2') {
                    handleAnswer(false);
                }
            }
        };

        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [
        awaitingNextSubset,
        currentCard,
        flipped,
        handleAnswer,
        isLeitnerMode,
        sessionComplete,
    ]);

    const leitnerProgress =
        navTotalCards > 0
            ? sessionComplete
                ? 100
                : Math.min(
                      99,
                      Math.round(
                          (Math.min(cardsAnswered, navTotalCards) / navTotalCards) *
                              100
                      )
                  )
            : 0;

    const randomGlobalProgress =
        progressMeta.cardsTotal > 0
            ? Math.round(
                  (progressMeta.cardsMasteredTotal / progressMeta.cardsTotal) * 100
              )
            : 0;
    const randomSubsetProgress =
        progressMeta.subsetCardsTotal > 0
            ? Math.round(
                  (progressMeta.subsetCardsMastered /
                      progressMeta.subsetCardsTotal) *
                      100
              )
            : 0;

    if (sessionComplete && results) {
        const grade =
            results.score >= 90
                ? 'A'
                : results.score >= 75
                  ? 'B'
                  : results.score >= 60
                    ? 'C'
                    : 'D';

        return (
            <div className="mx-auto max-w-lg text-center animate-bounce-in">
                <div className="mb-8">
                    <div className="mx-auto mb-4 flex h-24 w-24 items-center justify-center rounded-full bg-gradient-to-br from-primary-500 to-accent-500 text-4xl font-bold text-white">
                        {grade}
                    </div>
                    <h1 className="text-3xl font-bold text-surface-100">
                        Session Complete!
                    </h1>
                    <p className="mt-2 text-surface-200/60 capitalize">
                        {results.mode.replace('_', ' ')} mode
                    </p>
                </div>

                <div className="glass mx-auto mb-8 w-full max-w-sm rounded-2xl p-8">
                    <div className="mb-6">
                        <p className="text-6xl font-bold gradient-text">
                            {results.score}%
                        </p>
                        <p className="mt-1 text-sm text-surface-200/60">Score</p>
                    </div>

                    <div className="grid grid-cols-4 gap-3">
                        <div className="rounded-xl bg-surface-800/80 p-3">
                            <Target className="mx-auto mb-1 h-4 w-4 text-primary-400" />
                            <p className="text-lg font-bold text-surface-100">
                                {results.total_cards}
                            </p>
                            <p className="text-xs text-surface-200/50">Cards</p>
                        </div>
                        <div className="rounded-xl bg-success-500/10 p-3">
                            <Check className="mx-auto mb-1 h-4 w-4 text-success-400" />
                            <p className="text-lg font-bold text-success-400">
                                {results.correct}
                            </p>
                            <p className="text-xs text-surface-200/50">Good</p>
                        </div>
                        <div className="rounded-xl bg-danger-500/10 p-3">
                            <X className="mx-auto mb-1 h-4 w-4 text-danger-400" />
                            <p className="text-lg font-bold text-danger-400">
                                {results.incorrect}
                            </p>
                            <p className="text-xs text-surface-200/50">Again</p>
                        </div>
                        <div className="rounded-xl bg-surface-800/80 p-3">
                            <CircleGauge className="mx-auto mb-1 h-4 w-4 text-accent-400" />
                            <p className="text-lg font-bold text-surface-100">
                                {results.correct + results.incorrect}
                            </p>
                            <p className="text-xs text-surface-200/50">Answers</p>
                        </div>
                    </div>
                </div>

                <button
                    onClick={() => navigate('/')}
                    className="flex mx-auto items-center gap-2 rounded-xl bg-primary-500 px-6 py-3 text-sm font-semibold text-white hover:bg-primary-600 transition"
                >
                    <ArrowLeft className="h-4 w-4" /> Back to Dashboard
                </button>

                {isLeitnerMode && resolvedSetId && incorrectCardIds.length > 0 && (
                    <button
                        onClick={handleRetryDontKnow}
                        disabled={restarting}
                        className="mt-4 flex mx-auto items-center gap-2 rounded-xl bg-danger-500 px-6 py-3 text-sm font-semibold text-white hover:bg-danger-600 disabled:opacity-60 transition"
                        id="retry-dont-know-btn"
                    >
                        <RotateCcw className="h-4 w-4" />
                        {restarting
                            ? 'Restarting...'
                            : `Retry "Again" Cards (${incorrectCardIds.length})`}
                    </button>
                )}

                {restartError && (
                    <p className="mt-3 text-sm text-danger-400">{restartError}</p>
                )}
            </div>
        );
    }

    if (isRandomLoopMode && awaitingNextSubset && !sessionComplete) {
        return (
            <div className="mx-auto max-w-2xl">
                <div className="glass rounded-2xl p-8 text-center animate-slide-up">
                    <h2 className="text-2xl font-bold text-surface-100">
                        Subset Complete
                    </h2>
                    <p className="mt-2 text-surface-200/70">
                        Great. Choose how to continue with the next chunk.
                    </p>
                    <p className="mt-4 text-sm text-surface-200/60">
                        Mastered {progressMeta.cardsMasteredTotal}/
                        {progressMeta.cardsTotal} cards
                    </p>
                    <div className="mx-auto mt-5 max-w-xs text-left">
                        <label
                            htmlFor="next-subset-size-input"
                            className="mb-2 block text-xs font-medium uppercase tracking-wider text-surface-200/60"
                        >
                            Cards in next subset
                        </label>
                        <input
                            id="next-subset-size-input"
                            type="number"
                            min={1}
                            max={200}
                            value={nextSubsetSize}
                            onChange={(e) =>
                                setNextSubsetSize(
                                    clampSubsetSize(e.target.value, nextSubsetSize)
                                )
                            }
                            className="w-full rounded-xl border border-surface-700 bg-surface-900 px-3 py-2 text-sm text-surface-100 focus:border-primary-500 focus:outline-none"
                        />
                    </div>
                    <div className="mt-6 grid grid-cols-1 gap-3 md:grid-cols-2">
                        <button
                            onClick={handleAutoNextSubset}
                            disabled={subsetTransitioning}
                            className="rounded-xl bg-primary-500 px-4 py-3 text-sm font-semibold text-white hover:bg-primary-600 disabled:opacity-60 transition"
                            id="auto-next-subset-btn"
                        >
                            {subsetTransitioning ? 'Starting...' : 'Next Subset (Auto)'}
                        </button>
                        <button
                            onClick={handleOpenManualPicker}
                            disabled={subsetTransitioning}
                            className="rounded-xl border border-surface-600 bg-surface-900 px-4 py-3 text-sm font-semibold text-surface-100 hover:border-primary-500 transition"
                            id="manual-next-subset-btn"
                        >
                            Choose Cards Manually
                        </button>
                    </div>
                    {hydrationError && (
                        <p className="mt-4 text-sm text-danger-400">{hydrationError}</p>
                    )}
                </div>

                {pickerOpen && (
                    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
                        <div className="w-full max-w-2xl rounded-2xl border border-surface-700 bg-surface-950 p-5">
                            <div className="mb-3 flex items-center justify-between">
                                <h3 className="text-lg font-semibold text-surface-100">
                                    Manual Subset Selection
                                </h3>
                                <button
                                    onClick={() => setPickerOpen(false)}
                                    className="rounded-md p-1 text-surface-300 hover:bg-surface-800"
                                >
                                    <X className="h-4 w-4" />
                                </button>
                            </div>
                            <p className="mb-3 text-xs text-surface-300">
                                Select up to {nextSubsetSize} cards.
                            </p>

                            <div className="mb-3 flex gap-2">
                                <input
                                    value={pendingQuery}
                                    onChange={(e) => setPendingQuery(e.target.value)}
                                    className="flex-1 rounded-xl border border-surface-700 bg-surface-900 px-3 py-2 text-sm text-surface-100 focus:border-primary-500 focus:outline-none"
                                    placeholder="Search pending cards..."
                                />
                                <button
                                    onClick={() => fetchPending(0, pendingQuery)}
                                    className="rounded-xl bg-surface-800 px-3 py-2 text-sm text-surface-100 hover:bg-surface-700"
                                >
                                    <Search className="h-4 w-4" />
                                </button>
                            </div>

                            <div className="max-h-72 overflow-y-auto rounded-xl border border-surface-700">
                                {pendingLoading ? (
                                    <div className="p-4 text-sm text-surface-300">
                                        Loading...
                                    </div>
                                ) : (
                                    pendingCards.map((item) => {
                                        const checked = selectedPendingIds.includes(
                                            item.card_id
                                        );
                                        const disabled =
                                            !checked &&
                                            selectedPendingIds.length >=
                                                nextSubsetSize;
                                        return (
                                            <label
                                                key={item.card_id}
                                                className={`flex cursor-pointer items-start gap-3 border-b border-surface-800 p-3 text-sm ${
                                                    disabled ? 'opacity-50' : ''
                                                }`}
                                            >
                                                <input
                                                    type="checkbox"
                                                    checked={checked}
                                                    disabled={disabled}
                                                    onChange={() =>
                                                        togglePendingSelection(
                                                            item.card_id
                                                        )
                                                    }
                                                    className="mt-1"
                                                />
                                                <div>
                                                    <p className="text-surface-100">
                                                        {item.phrase}
                                                    </p>
                                                    {item.polish_meaning && (
                                                        <p className="text-xs text-surface-300">
                                                            {item.polish_meaning}
                                                        </p>
                                                    )}
                                                </div>
                                            </label>
                                        );
                                    })
                                )}
                            </div>

                            <div className="mt-3 flex items-center justify-between text-xs text-surface-300">
                                <span>
                                    Selected: {selectedPendingIds.length}/
                                    {nextSubsetSize}
                                </span>
                                <span>Total pending: {pendingTotal}</span>
                            </div>

                            <div className="mt-4 flex items-center justify-between">
                                <div className="flex gap-2">
                                    <button
                                        disabled={pendingOffset <= 0 || pendingLoading}
                                        onClick={() =>
                                            fetchPending(
                                                Math.max(0, pendingOffset - pendingLimit),
                                                pendingQuery
                                            )
                                        }
                                        className="rounded-lg bg-surface-800 px-3 py-2 text-xs text-surface-100 disabled:opacity-40"
                                    >
                                        Prev
                                    </button>
                                    <button
                                        disabled={
                                            pendingOffset + pendingLimit >= pendingTotal ||
                                            pendingLoading
                                        }
                                        onClick={() =>
                                            fetchPending(
                                                pendingOffset + pendingLimit,
                                                pendingQuery
                                            )
                                        }
                                        className="rounded-lg bg-surface-800 px-3 py-2 text-xs text-surface-100 disabled:opacity-40"
                                    >
                                        Next
                                    </button>
                                </div>
                                <button
                                    onClick={handleManualNextSubset}
                                    disabled={
                                        subsetTransitioning ||
                                        selectedPendingIds.length === 0
                                    }
                                    className="rounded-xl bg-primary-500 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
                                    id="manual-subset-confirm-btn"
                                >
                                    {subsetTransitioning ? (
                                        <span className="inline-flex items-center gap-2">
                                            <Loader2 className="h-4 w-4 animate-spin" />
                                            Starting...
                                        </span>
                                    ) : (
                                        'Start Selected Subset'
                                    )}
                                </button>
                            </div>
                            {pendingError && (
                                <p className="mt-3 text-xs text-danger-400">
                                    {pendingError}
                                </p>
                            )}
                        </div>
                    </div>
                )}
            </div>
        );
    }

    return (
        <div className="mx-auto max-w-2xl">
            {hydrationError && (
                <div className="mb-4 rounded-xl border border-danger-500/30 bg-danger-500/10 px-4 py-3 text-sm text-danger-300">
                    {hydrationError}
                </div>
            )}

            <div className="mb-8">
                {isRandomLoopMode ? (
                    <>
                        <div className="mb-2 flex items-center justify-between text-sm">
                            <span className="text-surface-200/60">
                                Global Progress: {progressMeta.cardsMasteredTotal}/
                                {progressMeta.cardsTotal}
                            </span>
                            <span className="font-medium text-primary-400">
                                {randomGlobalProgress}%
                            </span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-surface-800">
                            <div
                                className="h-full rounded-full bg-gradient-to-r from-primary-500 to-accent-500 transition-all duration-500"
                                style={{ width: `${randomGlobalProgress}%` }}
                            />
                        </div>
                        <div className="mt-3 mb-2 flex items-center justify-between text-sm">
                            <span className="text-surface-200/60">
                                Subset {progressMeta.currentSubsetIndex || 0}:{' '}
                                {progressMeta.subsetCardsMastered}/
                                {progressMeta.subsetCardsTotal}
                            </span>
                            <span className="font-medium text-accent-400">
                                {randomSubsetProgress}%
                            </span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-surface-800">
                            <div
                                className="h-full rounded-full bg-gradient-to-r from-accent-500 to-success-500 transition-all duration-500"
                                style={{ width: `${randomSubsetProgress}%` }}
                            />
                        </div>
                    </>
                ) : (
                    <>
                        <div className="mb-2 flex items-center justify-between text-sm">
                            <span className="text-surface-200/60">
                                {isLeitnerMode
                                    ? `Answers: ${cardsAnswered} | Queue left: ${cardsRemaining}`
                                    : `Card ${cardsAnswered + 1} of ${navTotalCards}`}
                            </span>
                            <span className="font-medium text-primary-400">
                                {leitnerProgress}%
                            </span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-surface-800">
                            <div
                                className="h-full rounded-full bg-gradient-to-r from-primary-500 to-accent-500 transition-all duration-500"
                                style={{ width: `${leitnerProgress}%` }}
                            />
                        </div>
                    </>
                )}
            </div>

            <div className="mb-8 flex items-center justify-center gap-8">
                <div className="flex items-center gap-2 text-success-400">
                    <Check className="h-4 w-4" />
                    <span className="font-semibold">{correct}</span>
                </div>
                <div className="flex items-center gap-2 text-danger-400">
                    <X className="h-4 w-4" />
                    <span className="font-semibold">{incorrect}</span>
                </div>
                {isRandomLoopMode && (
                    <div className="flex items-center gap-2 text-surface-200/70">
                        <Target className="h-4 w-4" />
                        <span className="font-semibold">
                            Remaining: {progressMeta.cardsRemainingTotal}
                        </span>
                    </div>
                )}
            </div>

            {currentCard ? (
                <div className="card-container relative mb-8 h-[30rem] md:h-[32rem]">
                    <div
                        className={`card-inner ${flipped ? 'flipped' : ''} ${
                            !useActiveRecall ? 'cursor-pointer' : ''
                        }`}
                        onClick={() => !flipped && !useActiveRecall && handleReveal()}
                    >
                        <div className="card-front glass flex flex-col items-center justify-center p-8">
                            <p className="mb-3 text-xs font-medium uppercase tracking-widest text-primary-400">
                                What does this mean?
                            </p>
                            <h2 className="text-center text-3xl font-bold text-surface-100">
                                {currentCard.phrase}
                            </h2>

                            {useActiveRecall ? (
                                <div className="mt-6 w-full max-w-md">
                                    <label className="mb-2 block text-xs font-medium uppercase tracking-wider text-surface-200/50">
                                        Your Recall Attempt
                                    </label>
                                    <textarea
                                        value={attemptText}
                                        onChange={(e) => setAttemptText(e.target.value)}
                                        onKeyDown={(e) => e.stopPropagation()}
                                        rows={3}
                                        className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition resize-none"
                                        placeholder="Type what you remember..."
                                        id="recall-attempt-input"
                                    />
                                    <button
                                        onClick={handleReveal}
                                        className="mt-3 w-full rounded-xl bg-primary-500 px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-600 transition"
                                        id="reveal-answer-btn"
                                    >
                                        Reveal Answer
                                    </button>
                                </div>
                            ) : (
                                <p className="mt-6 text-xs text-surface-200/40">
                                    Press Space or click to reveal
                                </p>
                            )}
                        </div>

                        <div className="card-back glass flex flex-col items-center justify-center overflow-y-auto p-8">
                            {currentCard.image_url && (
                                <img
                                    src={currentCard.image_url}
                                    alt={currentCard.phrase}
                                    className="mb-4 h-24 w-24 rounded-xl object-cover"
                                />
                            )}
                            {currentCard.polish_meaning?.trim() && (
                                <>
                                    <p className="mb-1 text-xs font-medium uppercase tracking-widest text-warning-400">
                                        Polish meaning
                                    </p>
                                    <p className="mb-4 text-center text-lg font-semibold text-surface-100">
                                        {currentCard.polish_meaning}
                                    </p>
                                </>
                            )}
                            <p className="mb-1 text-xs font-medium uppercase tracking-widest text-accent-400">
                                Explanation
                            </p>
                            <p className="mb-4 text-center text-lg text-surface-100">
                                {currentCard.explanation}
                            </p>
                            <p className="mb-1 text-xs font-medium uppercase tracking-widest text-success-400">
                                Example
                            </p>
                            <p className="text-center italic text-surface-200/80">
                                {currentCard.example_sentence}
                            </p>
                            {useActiveRecall && attemptText.trim() && (
                                <div className="mt-4 w-full rounded-xl border border-surface-700 bg-surface-900/60 p-3">
                                    <p className="text-xs font-medium uppercase tracking-widest text-surface-200/50">
                                        Your Attempt
                                    </p>
                                    <p className="mt-1 text-sm text-surface-200/80">
                                        {attemptText}
                                    </p>
                                </div>
                            )}
                        </div>
                    </div>
                </div>
            ) : (
                !sessionComplete && (
                    <div className="mb-8 rounded-2xl border border-surface-700 bg-surface-900/60 p-6 text-center text-surface-200/70">
                        Waiting for next card...
                    </div>
                )
            )}

            {flipped && !sessionComplete && currentCard && (
                <>
                    {isLeitnerMode ? (
                        <div className="grid grid-cols-2 gap-4 animate-slide-up md:grid-cols-4">
                            <button
                                onClick={() => handleAnswer('again')}
                                disabled={answering}
                                className="flex items-center justify-center gap-2 rounded-2xl bg-danger-500/15 border border-danger-500/30 px-4 py-3 text-sm font-semibold text-danger-400 hover:bg-danger-500/25 disabled:opacity-50 transition-all active:scale-95"
                                id="leitner-again-btn"
                            >
                                <CircleAlert className="h-4 w-4" /> Again
                            </button>
                            <button
                                onClick={() => handleAnswer('hard')}
                                disabled={answering}
                                className="flex items-center justify-center gap-2 rounded-2xl bg-warning-500/15 border border-warning-500/30 px-4 py-3 text-sm font-semibold text-warning-400 hover:bg-warning-500/25 disabled:opacity-50 transition-all active:scale-95"
                                id="leitner-hard-btn"
                            >
                                <CircleGauge className="h-4 w-4" /> Hard
                            </button>
                            <button
                                onClick={() => handleAnswer('good')}
                                disabled={answering}
                                className="flex items-center justify-center gap-2 rounded-2xl bg-success-500/15 border border-success-500/30 px-4 py-3 text-sm font-semibold text-success-400 hover:bg-success-500/25 disabled:opacity-50 transition-all active:scale-95"
                                id="leitner-good-btn"
                            >
                                <Check className="h-4 w-4" /> Good
                            </button>
                            <button
                                onClick={() => handleAnswer('easy')}
                                disabled={answering}
                                className="flex items-center justify-center gap-2 rounded-2xl bg-primary-500/15 border border-primary-500/30 px-4 py-3 text-sm font-semibold text-primary-300 hover:bg-primary-500/25 disabled:opacity-50 transition-all active:scale-95"
                                id="leitner-easy-btn"
                            >
                                <CircleCheck className="h-4 w-4" /> Easy
                            </button>
                        </div>
                    ) : (
                        <div className="flex items-center justify-center gap-6 animate-slide-up">
                            <button
                                onClick={() => handleAnswer(false)}
                                disabled={answering}
                                className="flex items-center gap-3 rounded-2xl bg-danger-500/15 border border-danger-500/30 px-8 py-4 text-lg font-semibold text-danger-400 hover:bg-danger-500/25 disabled:opacity-50 transition-all active:scale-95"
                                id="dont-know-btn"
                            >
                                <X className="h-5 w-5" /> Don't Know
                            </button>
                            <button
                                onClick={() => handleAnswer(true)}
                                disabled={answering}
                                className="flex items-center gap-3 rounded-2xl bg-success-500/15 border border-success-500/30 px-8 py-4 text-lg font-semibold text-success-400 hover:bg-success-500/25 disabled:opacity-50 transition-all active:scale-95"
                                id="know-btn"
                            >
                                <Check className="h-5 w-5" /> Know It
                            </button>
                        </div>
                    )}
                </>
            )}

            <div className="mt-6 text-center text-xs text-surface-200/30">
                {isLeitnerMode
                    ? 'Keyboard: Space/Enter = Reveal | 1=Again 2=Hard 3=Good 4=Easy'
                    : "Keyboard: Space = Flip | -> or 1 = Know | <- or 2 = Don't Know"}
            </div>
        </div>
    );
}

export default LearnSession;
