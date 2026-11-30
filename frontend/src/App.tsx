import { Route, Routes } from 'react-router'

import { AuthProvider } from './auth/AuthProvider'
import { Layout } from './components/Layout/Layout'
import { LoginPage } from './pages/Account/LoginPage'
import { RegisterPage } from './pages/Account/RegisterPage'
import { SettingsPage } from './pages/Account/SettingsPage'
import { ConversationPage } from './pages/History/ConversationPage'
import { HistoryPage } from './pages/History/HistoryPage'
import { HomePage } from './pages/Home/HomePage'
import { LearningPage } from './pages/Learning/LearningPage'
import { LibraryPage } from './pages/Library/LibraryPage'
import { NotFoundPage } from './pages/NotFound/NotFoundPage'
import { StudyPage } from './pages/Study/StudyPage'

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<HomePage />} />
          <Route path="/learn" element={<LearningPage />} />
          <Route path="/study" element={<StudyPage />} />
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/history/:id" element={<ConversationPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </AuthProvider>
  )
}
