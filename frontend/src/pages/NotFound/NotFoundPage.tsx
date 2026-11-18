import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { usePageTitle } from '../../accessibility/usePageTitle'
import { PageHeading } from '../../components/PageHeading/PageHeading'

export function NotFoundPage() {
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
