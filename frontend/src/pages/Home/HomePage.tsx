import { useContext } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { usePageTitle } from '../../accessibility/usePageTitle'
import { AuthContext } from '../../auth/authContext'
import { PageHeading } from '../../components/PageHeading/PageHeading'

const STEP_KEYS = ['step1', 'step2', 'step3', 'step4'] as const
const HOME_KEY_KEYS = ['move', 'activate', 'choose', 'stop', 'guide', 'answer'] as const

/**
 * Home page: a welcoming hero and action cards for sighted helpers, with the same
 * information available as plain text for screen-reader students (nothing auto-plays;
 * text is read by the student's own screen reader, at their voice and speed).
 */
export function HomePage() {
  const { t } = useTranslation()
  usePageTitle(t('pages.home.title'))
  const auth = useContext(AuthContext)
  const signedIn = auth?.status === 'signedIn'

  const cards = [
    { to: '/learn', titleKey: 'home.cards.learnTitle', textKey: 'home.cards.learnText' },
    { to: '/study', titleKey: 'home.cards.studyTitle', textKey: 'home.cards.studyText' },
    ...(signedIn
      ? [
          {
            to: '/history',
            titleKey: 'home.cards.historyTitle',
            textKey: 'home.cards.historyText',
          },
          {
            to: '/settings',
            titleKey: 'home.cards.settingsTitle',
            textKey: 'home.cards.settingsText',
          },
        ]
      : [
          {
            to: '/register',
            titleKey: 'home.cards.signInTitle',
            textKey: 'home.cards.signInText',
          },
        ]),
  ]

  return (
    <>
      <div className="app-hero rounded-3xl p-6 text-white shadow-lg sm:p-10">
        <p className="inline-block rounded-full border border-white/50 bg-white/10 px-4 py-1 text-sm font-bold">
          {t('home.badge')}
        </p>
        <div className="mt-4 [&_h1]:text-5xl [&_h1]:text-white">
          <PageHeading>{t('app.name')}</PageHeading>
        </div>
        <p className="mt-3 text-2xl font-bold">{t('app.tagline')}</p>
        <p className="mt-4 max-w-prose text-lg text-blue-50">{t('home.intro')}</p>
        <div className="mt-7 flex flex-wrap gap-3">
          <Link
            to="/learn"
            className="touch-target inline-flex items-center justify-center rounded-xl bg-white px-8 py-4 text-xl font-bold text-blue-900 shadow hover:bg-blue-50"
          >
            {t('home.start')}
          </Link>
          <a
            href="#how-it-works"
            className="touch-target inline-flex items-center justify-center rounded-xl border-2 border-white/70 px-6 py-3 text-lg font-bold text-white hover:bg-white/10"
          >
            {t('home.howTitle')}
          </a>
        </div>
      </div>

      <section aria-labelledby="home-menu-title" className="mt-10">
        <h2 id="home-menu-title" className="text-2xl font-bold sm:text-3xl">
          {t('home.menuTitle')}
        </h2>
        <ul className="mt-4 grid gap-4 sm:grid-cols-2">
          {cards.map((card) => (
            <li key={card.to}>
              <Link
                to={card.to}
                className="group block rounded-2xl border-2 border-blue-100 bg-white p-5 shadow-sm hover:border-blue-800 hover:shadow-md"
              >
                <span className="flex items-start justify-between gap-3">
                  <span className="text-xl font-bold text-blue-900 group-hover:underline">
                    {t(card.titleKey)}
                  </span>
                  <span aria-hidden="true" className="text-2xl font-bold text-blue-800">
                    →
                  </span>
                </span>
                <span className="mt-2 block text-base text-slate-700">{t(card.textKey)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section
        aria-labelledby="how-it-works"
        className="mt-10 rounded-2xl border-2 border-blue-100 bg-white p-6 shadow-sm"
      >
        <h2 id="how-it-works" className="text-2xl font-bold">
          {t('home.howTitle')}
        </h2>
        <ol className="mt-4 space-y-4 text-lg">
          {STEP_KEYS.map((key, index) => (
            <li key={key} className="flex gap-4">
              <span
                aria-hidden="true"
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-800 text-lg font-bold text-white"
              >
                {index + 1}
              </span>
              <span className="pt-1">{t(`home.steps.${key}`)}</span>
            </li>
          ))}
        </ol>
        <p className="mt-6 rounded-xl bg-blue-50 p-4 text-base text-blue-950">
          {t('home.voiceHint')}
        </p>
      </section>

      <section
        aria-labelledby="keyboard-help-title"
        className="mt-10 rounded-2xl border-2 border-blue-100 bg-white p-6 shadow-sm"
      >
        <h2 id="keyboard-help-title" className="text-2xl font-bold">
          {t('home.keysTitle')}
        </h2>
        <ul className="mt-4 space-y-2 text-lg">
          {HOME_KEY_KEYS.map((key) => (
            <li key={key}>{t(`home.keys.${key}`)}</li>
          ))}
        </ul>
        <p className="mt-4 text-base text-slate-700">{t('home.keysTip')}</p>
      </section>
    </>
  )
}
