/**
 * API Client Module
 *
 * Centralized Axios instance for communicating with the
 * FastAPI backend. All API calls go through this client.
 *
 * To add new API endpoints, create new exported functions
 * following the existing patterns.
 */

import axios from 'axios';

/** Base Axios instance with default configuration */
const api = axios.create({
    baseURL: '/api',
    headers: { 'Content-Type': 'application/json' },
});

// =============================================================================
// Sets API
// =============================================================================

/** Fetch all flashcard sets */
export const getSets = () => api.get('/sets');

/** Create a new flashcard set */
export const createSet = (data) => api.post('/sets', data);

/** Get a single set with all its cards */
export const getSet = (id) => api.get(`/sets/${id}`);

/** Update a set's name, description, or color */
export const updateSet = (id, data) => api.put(`/sets/${id}`, data);

/** Delete a set and all its cards */
export const deleteSet = (id) => api.delete(`/sets/${id}`);

// =============================================================================
// Cards API
// =============================================================================

/** Create a new flashcard (triggers AI generation) */
export const createCard = (data) => api.post('/cards', data);

/** Update a flashcard's content */
export const updateCard = (id, data) => api.put(`/cards/${id}`, data);

/** Delete a flashcard */
export const deleteCard = (id) => api.delete(`/cards/${id}`);

/** Search cards by phrase across all sets */
export const searchCards = (query) =>
    api.get('/cards/search', { params: { q: query } });

/** Preview AI-generated content without saving */
export const generatePreview = (data) => api.post('/cards/generate', data);

// =============================================================================
// Learning API
// =============================================================================

/** Start a new learning session */
export const startSession = (data) => api.post('/learn/start', data);

/** Get Leitner schedule hints for a specific set */
export const getLeitnerSchedule = (setId) =>
    api.get(`/learn/sets/${setId}/leitner-schedule`);

/** Get persisted learning progress summary for a set/mode */
export const getSetLearningProgress = (setId, mode = 'random_loop') =>
    api.get(`/learn/sets/${setId}/progress`, { params: { mode } });

/** Get the next card in a session */
export const getNextCard = (sessionId) => api.get(`/learn/${sessionId}/next`);

/** Hydrate full learning session state (supports refresh/resume) */
export const getLearningSessionState = (sessionId) =>
    api.get(`/learn/${sessionId}/state`);

/** Submit an answer for the current card */
export const submitAnswer = (sessionId, data) =>
    api.post(`/learn/${sessionId}/answer`, data);

/** Get final session results */
export const getSessionResults = (sessionId) =>
    api.get(`/learn/${sessionId}/results`);

/** List pending cards for manual next-subset selection */
export const getPendingCards = (sessionId, params) =>
    api.get(`/learn/${sessionId}/pending-cards`, { params });

/** Activate next subset (auto or manual) */
export const activateNextSubset = (sessionId, data = {}) =>
    api.post(`/learn/${sessionId}/next-subset`, data);

// =============================================================================
// Mixed Quiz API
// =============================================================================

/** Get Mixed Quiz configuration and limits */
export const getQuizConfig = () => api.get('/quiz/config');

/** Start a new Mixed Quiz session */
export const startQuizSession = (data) => api.post('/quiz/start', data);

/** Submit an answer in Mixed Quiz */
export const submitQuizAnswer = (sessionId, data) =>
    api.post(`/quiz/${sessionId}/answer`, data);

/** Get final Mixed Quiz results */
export const getQuizResults = (sessionId) =>
    api.get(`/quiz/${sessionId}/results`);

// =============================================================================
// Import/Export API
// =============================================================================

/** Export a set as JSON */
export const exportSet = (setId) =>
    api.get(`/export/${setId}`, { responseType: 'blob' });

/** Import a set from a JSON file */
export const importSet = (file) => {
    const formData = new FormData();
    formData.append('file', file);
    return api.post('/import', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
    });
};

export default api;
