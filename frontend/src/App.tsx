import { Route, Routes } from 'react-router'

import { Layout } from './components/Layout/Layout'
import { HomePage } from './pages/Home/HomePage'
import { LearningPage } from './pages/Learning/LearningPage'
import { NotFoundPage } from './pages/NotFound/NotFoundPage'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/learn" element={<LearningPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
