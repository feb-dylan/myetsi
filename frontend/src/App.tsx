import { useTranslation } from 'react-i18next'
import { Link, Route, Routes } from 'react-router'

import { usePageTitle } from './accessibility/usePageTitle'
import { Layout } from './components/Layout/Layout'
import { PageHeading } from './components/PageHeading/PageHeading'

// Placeholder pages. Real Home and Learning pages arrive in Task 5.
function HomePlaceholder() {
  const { t } = useTranslation()
  usePageTitle(t('pages.home.title'))
  return (
    <>
      <PageHeading>{t('app.name')}</PageHeading>
      <p className="mt-2 text-lg">{t('app.tagline')}</p>
    </>
  )
}

function NotFound() {
  const { t } = useTranslation()
  usePageTitle(t('notFound.title'))
  return (
    <>
      <PageHeading>{t('notFound.title')}</PageHeading>
      <Link
        to="/"
        className="touch-target mt-4 inline-flex items-center text-lg text-blue-800 underline"
      >
        {t('notFound.backHome')}
      </Link>
    </>
  )
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<HomePlaceholder />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
