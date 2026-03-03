/**
 * ImportExport Page
 *
 * Allows users to export flashcard sets as JSON files
 * and import sets from uploaded JSON files.
 */

import { useState, useEffect } from 'react';
import { getSets, exportSet, importSet } from '../api/client';
import {
    Download,
    Upload,
    FileJson,
    Check,
    ArrowDownUp,
    Loader2,
} from 'lucide-react';

function ImportExport() {
    const [sets, setSets] = useState([]);
    const [loading, setLoading] = useState(true);
    const [exporting, setExporting] = useState(null); // set id being exported
    const [importing, setImporting] = useState(false);
    const [message, setMessage] = useState({ type: '', text: '' });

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

    /** Export a set as a downloadable JSON file */
    const handleExport = async (set) => {
        setExporting(set.id);
        setMessage({ type: '', text: '' });

        try {
            const res = await exportSet(set.id);
            // Create download link
            const blob = new Blob([JSON.stringify(res.data, null, 2)], {
                type: 'application/json',
            });
            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.href = url;
            link.download = `${set.name}.json`;
            link.click();
            URL.revokeObjectURL(url);

            setMessage({
                type: 'success',
                text: `"${set.name}" exported successfully!`,
            });
        } catch (err) {
            setMessage({
                type: 'error',
                text: 'Failed to export set.',
            });
        } finally {
            setExporting(null);
        }
    };

    /** Import a set from a JSON file */
    const handleImport = async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;

        setImporting(true);
        setMessage({ type: '', text: '' });

        try {
            const res = await importSet(file);
            setMessage({
                type: 'success',
                text: `Imported "${res.data.name}" with ${res.data.cards_imported} cards!`,
            });
            loadSets();
        } catch (err) {
            setMessage({
                type: 'error',
                text:
                    err.response?.data?.detail ||
                    'Failed to import file. Ensure it is a valid JSON.',
            });
        } finally {
            setImporting(false);
            // Reset file input
            e.target.value = '';
        }
    };

    return (
        <div className="mx-auto max-w-3xl">
            {/* Header */}
            <div className="mb-10">
                <h1 className="text-3xl font-bold text-surface-100">
                    <span className="gradient-text">Import & Export</span>
                </h1>
                <p className="mt-2 text-surface-200/60">
                    Share flashcard sets as JSON files or import them from others.
                </p>
            </div>

            {/* Message */}
            {message.text && (
                <div
                    className={`mb-6 rounded-xl px-4 py-3 text-sm animate-fade-in ${message.type === 'success'
                            ? 'bg-success-500/10 border border-success-500/20 text-success-400'
                            : 'bg-danger-500/10 border border-danger-500/20 text-danger-400'
                        }`}
                >
                    {message.text}
                </div>
            )}

            {/* Import section */}
            <div className="glass rounded-2xl p-8 mb-8">
                <div className="flex items-center gap-3 mb-6">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-500/15">
                        <Upload className="h-5 w-5 text-accent-400" />
                    </div>
                    <div>
                        <h2 className="text-lg font-semibold text-surface-100">
                            Import Set
                        </h2>
                        <p className="text-sm text-surface-200/50">
                            Upload a .json file to create a new set
                        </p>
                    </div>
                </div>

                <label
                    className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-surface-700 px-8 py-12 transition-all hover:border-primary-500/50 hover:bg-surface-800/30 ${importing ? 'pointer-events-none opacity-60' : ''
                        }`}
                    id="import-dropzone"
                >
                    {importing ? (
                        <Loader2 className="mb-3 h-8 w-8 animate-spin text-primary-400" />
                    ) : (
                        <FileJson className="mb-3 h-8 w-8 text-surface-200/40" />
                    )}
                    <p className="mb-1 text-sm font-medium text-surface-200/80">
                        {importing ? 'Importing...' : 'Click to upload JSON file'}
                    </p>
                    <p className="text-xs text-surface-200/40">
                        Supports .json flashcard exports
                    </p>
                    <input
                        type="file"
                        accept=".json"
                        onChange={handleImport}
                        className="hidden"
                    />
                </label>
            </div>

            {/* Export section */}
            <div className="glass rounded-2xl p-8">
                <div className="flex items-center gap-3 mb-6">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-500/15">
                        <Download className="h-5 w-5 text-primary-400" />
                    </div>
                    <div>
                        <h2 className="text-lg font-semibold text-surface-100">
                            Export Sets
                        </h2>
                        <p className="text-sm text-surface-200/50">
                            Download a set as a shareable .json file
                        </p>
                    </div>
                </div>

                {loading ? (
                    <div className="space-y-3">
                        {[1, 2].map((i) => (
                            <div key={i} className="shimmer h-16 rounded-xl" />
                        ))}
                    </div>
                ) : sets.length === 0 ? (
                    <p className="text-center text-sm text-surface-200/50 py-8">
                        No sets to export. Create a set first!
                    </p>
                ) : (
                    <div className="space-y-3">
                        {sets.map((set) => (
                            <div
                                key={set.id}
                                className="flex items-center justify-between rounded-xl bg-surface-800/50 px-5 py-4 transition hover:bg-surface-800"
                            >
                                <div className="flex items-center gap-3">
                                    <div
                                        className="h-3 w-3 rounded-full"
                                        style={{ backgroundColor: set.color }}
                                    />
                                    <div>
                                        <p className="font-medium text-surface-100">
                                            {set.name}
                                        </p>
                                        <p className="text-xs text-surface-200/50">
                                            {set.card_count} cards
                                        </p>
                                    </div>
                                </div>
                                <button
                                    onClick={() => handleExport(set)}
                                    disabled={exporting === set.id}
                                    className="flex items-center gap-2 rounded-lg bg-primary-500/15 px-4 py-2 text-sm font-medium text-primary-400 hover:bg-primary-500/25 disabled:opacity-50 transition"
                                    id={`export-set-${set.id}`}
                                >
                                    {exporting === set.id ? (
                                        <Loader2 className="h-4 w-4 animate-spin" />
                                    ) : (
                                        <Download className="h-4 w-4" />
                                    )}
                                    Export
                                </button>
                            </div>
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
}

export default ImportExport;
