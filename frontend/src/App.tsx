import { Route, Routes } from 'react-router-dom';
import { AppLayout } from './layouts/AppLayout';
import { OverviewPage } from './pages/OverviewPage';
import { LeadsPage } from './pages/LeadsPage';
import { LeadDetailPage } from './pages/LeadDetailPage';
import { SimulatorPage } from './pages/SimulatorPage';
import { ConversationsPage } from './pages/ConversationsPage';
import { ReviewsPage } from './pages/ReviewsPage';
import { MeetingsPage } from './pages/MeetingsPage';
import { EvaluationPage } from './pages/EvaluationPage';
import { LogsPage } from './pages/LogsPage';
import { ErrorsPage } from './pages/ErrorsPage';
import { SettingsPage } from './pages/SettingsPage';

export function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/leads" element={<LeadsPage />} />
        <Route path="/leads/:leadId" element={<LeadDetailPage />} />
        <Route path="/simulator" element={<SimulatorPage />} />
        <Route path="/conversations" element={<ConversationsPage />} />
        <Route path="/reviews" element={<ReviewsPage />} />
        <Route path="/meetings" element={<MeetingsPage />} />
        <Route path="/evaluation" element={<EvaluationPage />} />
        <Route path="/logs" element={<LogsPage />} />
        <Route path="/errors" element={<ErrorsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
    </Routes>
  );
}
