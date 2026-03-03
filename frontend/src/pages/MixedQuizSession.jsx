/**
 * MixedQuizSession Page
 *
 * Handles one Mixed Quiz run:
 *  - question-by-question answering
 *  - immediate feedback after each answer
 *  - running points
 *  - final summary with words to repeat
 */

import { useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import {
    getQuizResults,
    submitQuizAnswer,
} from '../api/client';
import {
    AlertTriangle,
    ArrowLeft,
    ArrowRight,
    CheckCircle2,
    ListChecks,
    Trophy,
    XCircle,
} from 'lucide-react';

function MixedQuizSession() {
    const { sessionId } = useParams();
    const location = useLocation();
    const navigate = useNavigate();

    const {
        setId,
        totalQuestions = 0,
        firstQuestion = null,
        maxPoints = 0,
    } = location.state || {};

    const [currentQuestion, setCurrentQuestion] = useState(firstQuestion);
    const [typedAnswer, setTypedAnswer] = useState('');
    const [selectedOption, setSelectedOption] = useState('');
    const [feedback, setFeedback] = useState(null);
    const [queuedNextQuestion, setQueuedNextQuestion] = useState(null);
    const [answeredCount, setAnsweredCount] = useState(0);
    const [totalPoints, setTotalPoints] = useState(0);
    const [maxTotalPoints, setMaxTotalPoints] = useState(maxPoints || 0);
    const [submitting, setSubmitting] = useState(false);
    const [error, setError] = useState('');
    const [questionStartedAt, setQuestionStartedAt] = useState(Date.now());
    const [results, setResults] = useState(null);

    const isMcq = currentQuestion?.question_type?.startsWith('mcq');
    const answerValue = isMcq ? selectedOption : typedAnswer.trim();
    const progress = totalQuestions
        ? Math.round((answeredCount / totalQuestions) * 100)
        : 0;

    const canSubmit = Boolean(currentQuestion) && Boolean(answerValue) && !feedback;

    const loadFinalResults = async () => {
        const res = await getQuizResults(sessionId);
        setResults(res.data);
    };

    const handleSubmit = async () => {
        if (!canSubmit || submitting || !currentQuestion) return;

        setSubmitting(true);
        setError('');
        try {
            const res = await submitQuizAnswer(sessionId, {
                question_id: currentQuestion.id,
                answer: answerValue,
                latency_ms: Math.max(Date.now() - questionStartedAt, 0),
            });
            const data = res.data;
            setFeedback(data);
            setAnsweredCount((count) => count + 1);
            setTotalPoints(data.total_points || 0);
            setMaxTotalPoints(data.max_points || maxTotalPoints || 0);
            setQueuedNextQuestion(data.next_question || null);

            if (data.session_complete) {
                await loadFinalResults();
            }
        } catch (err) {
            setError(err.response?.data?.detail || 'Failed to submit answer.');
        } finally {
            setSubmitting(false);
        }
    };

    const handleNextQuestion = () => {
        if (!queuedNextQuestion) return;
        setCurrentQuestion(queuedNextQuestion);
        setQueuedNextQuestion(null);
        setFeedback(null);
        setTypedAnswer('');
        setSelectedOption('');
        setQuestionStartedAt(Date.now());
    };

    if (results) {
        return (
            <div className="mx-auto max-w-3xl animate-fade-in">
                <div className="mb-8 text-center">
                    <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-warning-500 to-warning-400">
                        <Trophy className="h-8 w-8 text-surface-950" />
                    </div>
                    <h1 className="text-3xl font-bold text-surface-100">
                        Mixed Quiz Complete
                    </h1>
                    <p className="mt-2 text-surface-200/60">
                        Immediate feedback session summary
                    </p>
                </div>

                <div className="glass rounded-2xl p-6">
                    <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
                        <div className="rounded-xl bg-surface-900/70 p-4 text-center">
                            <p
                                className="text-2xl font-bold gradient-text"
                                id="mixed-quiz-results-score"
                            >
                                {results.score}%
                            </p>
                            <p className="mt-1 text-xs text-surface-200/60">Score</p>
                        </div>
                        <div className="rounded-xl bg-surface-900/70 p-4 text-center">
                            <p className="text-xl font-bold text-surface-100">
                                {results.points}/{results.max_points}
                            </p>
                            <p className="mt-1 text-xs text-surface-200/60">Points</p>
                        </div>
                        <div className="rounded-xl bg-success-500/10 p-4 text-center">
                            <p className="text-xl font-bold text-success-400">
                                {results.correct}
                            </p>
                            <p className="mt-1 text-xs text-surface-200/60">Correct</p>
                        </div>
                        <div className="rounded-xl bg-danger-500/10 p-4 text-center">
                            <p className="text-xl font-bold text-danger-400">
                                {results.incorrect}
                            </p>
                            <p className="mt-1 text-xs text-surface-200/60">Incorrect</p>
                        </div>
                        <div className="rounded-xl bg-surface-900/70 p-4 text-center">
                            <p className="text-xl font-bold text-surface-100">
                                {results.total_questions}
                            </p>
                            <p className="mt-1 text-xs text-surface-200/60">Questions</p>
                        </div>
                    </div>

                    <div className="mt-6">
                        <h2 className="text-sm font-semibold uppercase tracking-wider text-surface-200/70">
                            Words To Repeat
                        </h2>
                        {results.words_to_repeat.length > 0 ? (
                            <div className="mt-3 space-y-2">
                                {results.words_to_repeat.map((row) => (
                                    <div
                                        key={row.card_id}
                                        className="rounded-xl border border-warning-500/25 bg-warning-500/10 p-3"
                                        id={`mixed-quiz-repeat-card-${row.card_id}`}
                                    >
                                        <p className="font-semibold text-surface-100">
                                            {row.phrase}
                                        </p>
                                        <p className="mt-1 text-xs text-surface-200/70">
                                            Incorrect: {row.incorrect_count} / Attempts:{' '}
                                            {row.attempts}
                                        </p>
                                    </div>
                                ))}
                            </div>
                        ) : (
                            <p className="mt-3 text-sm text-success-400">
                                No weak words detected in this quiz.
                            </p>
                        )}
                    </div>
                </div>

                <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
                    <button
                        onClick={() => navigate(`/sets/${setId}`)}
                        className="rounded-xl border border-surface-700 px-5 py-2.5 text-sm font-medium text-surface-200/80 hover:bg-surface-800 transition"
                    >
                        Back to Set
                    </button>
                    <button
                        onClick={() => navigate('/')}
                        className="rounded-xl bg-primary-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-primary-600 transition"
                    >
                        Back to Dashboard
                    </button>
                </div>
            </div>
        );
    }

    if (!currentQuestion) {
        return (
            <div className="mx-auto max-w-xl text-center animate-fade-in">
                <div className="glass rounded-2xl p-8">
                    <ListChecks className="mx-auto mb-3 h-8 w-8 text-warning-400" />
                    <h1 className="text-xl font-semibold text-surface-100">
                        Quiz Session Not Ready
                    </h1>
                    <p className="mt-2 text-sm text-surface-200/70">
                        Missing current question payload. Please start quiz again.
                    </p>
                    <button
                        onClick={() => navigate(`/sets/${setId}/learn`)}
                        className="mt-5 rounded-xl bg-primary-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-primary-600 transition"
                    >
                        Back to Learn Setup
                    </button>
                </div>
            </div>
        );
    }

    return (
        <div className="mx-auto max-w-3xl">
            <button
                onClick={() => navigate(`/sets/${setId}`)}
                className="mb-4 flex items-center gap-2 text-sm text-surface-200/60 hover:text-primary-400 transition"
            >
                <ArrowLeft className="h-4 w-4" /> Back to Set
            </button>

            <div className="mb-6">
                <div className="mb-2 flex items-center justify-between text-sm">
                    <span className="text-surface-200/70">
                        Question {currentQuestion.position} / {totalQuestions}
                    </span>
                    <span className="font-medium text-warning-300">{progress}%</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-surface-800">
                    <div
                        className="h-full rounded-full bg-gradient-to-r from-warning-500 to-warning-400 transition-all duration-500"
                        style={{ width: `${progress}%` }}
                    />
                </div>
            </div>

            <div className="mb-6 grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="rounded-xl bg-surface-900/70 p-4">
                    <p className="text-xs uppercase tracking-wider text-surface-200/50">
                        Running points
                    </p>
                    <p className="mt-1 text-xl font-bold text-surface-100">
                        {totalPoints} / {maxTotalPoints}
                    </p>
                </div>
                <div className="rounded-xl bg-surface-900/70 p-4">
                    <p className="text-xs uppercase tracking-wider text-surface-200/50">
                        Question type
                    </p>
                    <p className="mt-1 text-xl font-bold text-surface-100">
                        {currentQuestion.question_type.replace('_', ' ')}
                    </p>
                </div>
            </div>

            <div className="glass rounded-2xl p-6">
                <p className="mb-2 text-xs uppercase tracking-wider text-warning-300">
                    English only
                </p>
                <h1
                    className="text-xl font-semibold text-surface-100"
                    id="mixed-quiz-question-prompt"
                >
                    {currentQuestion.prompt}
                </h1>

                {isMcq ? (
                    <div className="mt-5 grid grid-cols-1 gap-3">
                        {currentQuestion.options.map((option, index) => (
                            <button
                                key={`${option}-${index}`}
                                onClick={() => !feedback && setSelectedOption(option)}
                                disabled={Boolean(feedback)}
                                className={`rounded-xl border px-4 py-3 text-left text-sm transition ${
                                    selectedOption === option
                                        ? 'border-primary-500 bg-primary-500/15 text-surface-100'
                                        : 'border-surface-700 bg-surface-900/70 text-surface-200/80 hover:bg-surface-800'
                                } ${
                                    feedback ? 'cursor-not-allowed opacity-80' : ''
                                }`}
                                id={`mixed-quiz-option-${index + 1}`}
                            >
                                <span className="mr-2 text-xs text-surface-200/50">
                                    {index + 1}.
                                </span>
                                {option}
                            </button>
                        ))}
                    </div>
                ) : (
                    <div className="mt-5">
                        <textarea
                            value={typedAnswer}
                            onChange={(e) => setTypedAnswer(e.target.value)}
                            onKeyDown={(e) => {
                                if (e.key === 'Enter' && !e.shiftKey) {
                                    e.preventDefault();
                                    if (canSubmit) {
                                        handleSubmit();
                                    }
                                }
                            }}
                            disabled={Boolean(feedback)}
                            placeholder="Type your answer in English..."
                            className="w-full rounded-xl border border-surface-700 bg-surface-900 px-4 py-3 text-sm text-surface-100 placeholder:text-surface-200/40 focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500 transition resize-none"
                            rows={3}
                            id="mixed-quiz-answer-input"
                        />
                    </div>
                )}

                {!feedback && (
                    <button
                        onClick={handleSubmit}
                        disabled={!canSubmit || submitting}
                        className="mt-5 flex w-full items-center justify-center gap-2 rounded-xl bg-warning-500 px-4 py-3 text-sm font-semibold text-surface-950 hover:bg-warning-400 disabled:opacity-60 transition"
                        id="mixed-quiz-submit-btn"
                    >
                        {submitting ? 'Checking...' : 'Submit Answer'}
                    </button>
                )}

                {feedback && (
                    <div
                        className={`mt-5 rounded-xl border p-4 ${
                            feedback.is_correct
                                ? 'border-success-500/40 bg-success-500/10'
                                : 'border-danger-500/40 bg-danger-500/10'
                        }`}
                        id="mixed-quiz-feedback-panel"
                    >
                        <div className="flex items-center gap-2">
                            {feedback.is_correct ? (
                                <CheckCircle2 className="h-5 w-5 text-success-400" />
                            ) : (
                                <XCircle className="h-5 w-5 text-danger-400" />
                            )}
                            <p className="font-semibold text-surface-100">
                                {feedback.is_correct ? 'Correct' : 'Incorrect'}
                            </p>
                            <p className="text-sm text-surface-200/70">
                                +{feedback.points_awarded} point(s)
                            </p>
                        </div>

                        {feedback.warning && (
                            <div className="mt-3 flex items-start gap-2 rounded-lg border border-warning-500/35 bg-warning-500/10 px-3 py-2">
                                <AlertTriangle className="mt-0.5 h-4 w-4 text-warning-400" />
                                <p className="text-sm text-warning-300">
                                    {feedback.warning}
                                </p>
                            </div>
                        )}

                        <p className="mt-3 text-sm text-surface-200/80">
                            <span className="font-semibold text-surface-100">
                                Correct answer:
                            </span>{' '}
                            {feedback.correct_answer}
                        </p>
                        <p className="mt-1 text-sm text-surface-200/80">
                            <span className="font-semibold text-surface-100">
                                Feedback:
                            </span>{' '}
                            {feedback.feedback}
                        </p>

                        {!feedback.session_complete && queuedNextQuestion && (
                            <button
                                onClick={handleNextQuestion}
                                className="mt-4 flex items-center gap-2 rounded-xl bg-primary-500 px-4 py-2.5 text-sm font-semibold text-white hover:bg-primary-600 transition"
                                id="mixed-quiz-next-btn"
                            >
                                Next Question <ArrowRight className="h-4 w-4" />
                            </button>
                        )}
                    </div>
                )}

                {error && (
                    <p className="mt-4 text-sm text-danger-400">{error}</p>
                )}
            </div>
        </div>
    );
}

export default MixedQuizSession;
