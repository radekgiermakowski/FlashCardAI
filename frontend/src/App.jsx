/**
 * Root Application Component
 *
 * Sets up React Router with all page routes and wraps
 * the app in a consistent layout shell.
 */

import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import SetDetail from './pages/SetDetail';
import CreateCard from './pages/CreateCard';
import LearnSetup from './pages/LearnSetup';
import LearnSession from './pages/LearnSession';
import MixedQuizSession from './pages/MixedQuizSession';
import ImportExport from './pages/ImportExport';

function App() {
    return (
        <BrowserRouter>
            <Routes>
                <Route path="/" element={<Layout />}>
                    <Route index element={<Dashboard />} />
                    <Route path="sets/:id" element={<SetDetail />} />
                    <Route path="sets/:id/add-card" element={<CreateCard />} />
                    <Route path="sets/:id/learn" element={<LearnSetup />} />
                    <Route path="learn/:sessionId" element={<LearnSession />} />
                    <Route path="quiz/:sessionId" element={<MixedQuizSession />} />
                    <Route path="import-export" element={<ImportExport />} />
                </Route>
            </Routes>
        </BrowserRouter>
    );
}

export default App;
