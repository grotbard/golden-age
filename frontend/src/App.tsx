import { Route, Routes } from 'react-router'
import { Layout } from './components/Layout'
import { AccountPage } from './pages/AccountPage'
import { CommitteePage, MinistryPage } from './pages/HoldersPage'
import { HomePage } from './pages/HomePage'
import { LawPage } from './pages/LawPage'
import { LawsPage } from './pages/LawsPage'
import { LegislatorPage } from './pages/LegislatorPage'
import { LegislatorsPage } from './pages/LegislatorsPage'
import { LoginPage } from './pages/LoginPage'
import { MethodPage } from './pages/MethodPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { PrivacyPage } from './pages/PrivacyPage'
import { TrendListPage } from './pages/TrendListPage'
import { TrendsPage } from './pages/TrendsPage'
import { ViewsPage } from './pages/ViewsPage'

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/laws" element={<LawsPage />} />
        <Route path="/laws/:id" element={<LawPage />} />
        <Route path="/legislators" element={<LegislatorsPage />} />
        <Route path="/legislators/:id" element={<LegislatorPage />} />
        <Route path="/committees/:id" element={<CommitteePage />} />
        <Route path="/ministries/:id" element={<MinistryPage />} />
        <Route path="/trends" element={<TrendsPage />} />
        <Route path="/trends/:chart/:measure" element={<TrendListPage />} />
        <Route path="/views" element={<ViewsPage />} />
        <Route path="/account" element={<AccountPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/method" element={<MethodPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
