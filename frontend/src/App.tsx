import { useTranslation } from 'react-i18next'
import { Link, Route, Routes } from 'react-router'

// Placeholder routes. Real Home and Learning pages arrive in Task 5,
// the accessible layout (skip link, announcer, focus handling) in Task 4.
function HomePlaceholder() {
  const { t } = useTranslation()
  return (
    <main className="mx-auto max-w-2xl p-6">
      <h1 className="text-3xl font-bold">{t('app.name')}</h1>
      <p className="mt-2 text-lg">{t('app.tagline')}</p>
    </main>
  )
}

function NotFound() {
  const { t } = useTranslation()
  return (
    <main className="mx-auto max-w-2xl p-6">
      <h1 className="text-3xl font-bold">{t('notFound.title')}</h1>
      <Link to="/" className="mt-4 inline-block text-lg text-blue-800 underline">
        {t('notFound.backHome')}
      </Link>
    </main>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePlaceholder />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
