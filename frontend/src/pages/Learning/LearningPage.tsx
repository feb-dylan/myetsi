import { useTranslation } from 'react-i18next'

import { usePageTitle } from '../../accessibility/usePageTitle'
import { PageHeading } from '../../components/PageHeading/PageHeading'

/** Voice session screen. Recording controls are added in Task 7. */
export function LearningPage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.learning.title'))

  return (
    <>
      <PageHeading>{t('pages.learning.title')}</PageHeading>
      <p className="mt-2 text-lg">{t('learning.intro')}</p>

      <section aria-labelledby="voice-controls" className="mt-8">
        <h2 id="voice-controls" className="text-2xl font-bold">
          {t('learning.controlsTitle')}
        </h2>
        <p className="mt-3 text-lg">{t('learning.controlsComing')}</p>
      </section>
    </>
  )
}
