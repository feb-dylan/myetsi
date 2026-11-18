import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { usePageTitle } from '../../accessibility/usePageTitle'
import { PageHeading } from '../../components/PageHeading/PageHeading'

const STEP_KEYS = ['step1', 'step2', 'step3', 'step4'] as const

/**
 * Introduction is plain text, read by the student's own screen reader (their
 * voice and speed). Nothing auto-plays. Phase 4 adds a "Listen" button that plays
 * a MyanmarTTS recording of the same text.
 */
export function HomePage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.home.title'))

  return (
    <>
      <PageHeading>{t('app.name')}</PageHeading>
      <p className="mt-2 text-xl">{t('app.tagline')}</p>
      <p className="mt-4 text-lg">{t('home.intro')}</p>

      <section aria-labelledby="how-it-works" className="mt-8">
        <h2 id="how-it-works" className="text-2xl font-bold">
          {t('home.howTitle')}
        </h2>
        <ol className="mt-3 list-decimal space-y-2 ps-8 text-lg">
          {STEP_KEYS.map((key) => (
            <li key={key}>{t(`home.steps.${key}`)}</li>
          ))}
        </ol>
      </section>

      <Link
        to="/learn"
        className="touch-target mt-10 inline-flex items-center justify-center rounded-lg bg-blue-800 px-8 py-4 text-xl font-bold text-white hover:bg-blue-900"
      >
        {t('home.start')}
      </Link>
    </>
  )
}
