import { Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { HomePage } from './pages/HomePage'
import { LawPage } from './pages/LawPage'
import { LawsPage } from './pages/LawsPage'
import { LegislatorPage } from './pages/LegislatorPage'
import { LegislatorsPage } from './pages/LegislatorsPage'
import { LoginPage } from './pages/LoginPage'
import { MethodPage } from './pages/MethodPage'
import { NotFoundPage } from './pages/NotFoundPage'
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
        <Route path="/trends" element={<TrendsPage />} />
        <Route path="/trends/:chart/:measure" element={<TrendListPage />} />
        <Route path="/views" element={<ViewsPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/method" element={<MethodPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
