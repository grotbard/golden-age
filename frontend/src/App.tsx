import { Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { LawPage } from './pages/LawPage'
import { LawsPage } from './pages/LawsPage'
import { MethodPage } from './pages/MethodPage'
import { ViewsPage } from './pages/ViewsPage'

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<LawsPage />} />
        <Route path="/laws/:id" element={<LawPage />} />
        <Route path="/views" element={<ViewsPage />} />
        <Route path="/method" element={<MethodPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
