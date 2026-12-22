import { Routes, Route } from 'react-router-dom';
import HomePage from './pages/HomePage';
import NotificationsPage from './pages/NotificationsPage';
import AdminPage from './pages/AdminPage';
import NewDealPage from './pages/NewDealPage';
import DealPage from './pages/DealPage';
import ProcessPage from './pages/ProcessPage';
import NotFoundPage from './pages/NotFoundPage';

export default function App() {
  return (
    <div className="app">
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/notifications" element={<NotificationsPage />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="/admin/processes/:name" element={<ProcessPage />} />
        <Route path="/deals/new" element={<NewDealPage />} />
        <Route path="/deals/:dealId" element={<DealPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </div>
  );
}
