import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'

import { announce } from '../../accessibility/announcements'
import { LiveAnnouncer } from '../../accessibility/LiveAnnouncer'
import { useAuth } from '../../auth/authContext'
import { useSpokenGuide } from '../../hooks/useSpokenGuide'
import { SUPPORTED_LANGUAGES, type Language } from '../../i18n'
import { SITE_LANGUAGE_STORAGE_KEY, writeStorage } from '../../services/preferences'
import { GuideBar } from './GuideBar'

export const MAIN_CONTENT_ID = 'main-content'

const NAV_ITEMS = [
  { to: '/', key: 'nav.home' },
  { to: '/learn', key: 'nav.learning' },
  { to: '/study', key: 'nav.study' },
] as const

/** Helpers (accounts with the admin role) manage the library's books. */
const HELPER_ITEMS = [{ to: '/library', key: 'nav.library' }] as const

const SIGNED_IN_ITEMS = [
  { to: '/history', key: 'nav.history' },
  { to: '/settings', key: 'nav.settings' },
] as const

const GUEST_ITEMS = [
  { to: '/login', key: 'nav.signIn' },
  { to: '/register', key: 'nav.register' },
] as const

const navLinkClass =
  'touch-target inline-flex items-center rounded px-3 text-lg underline-offset-4 hover:underline aria-[current=page]:font-bold aria-[current=page]:underline'

/** Moves focus to the new page's <h1> after client-side navigation (not on first load). */
function useFocusOnRouteChange(mainRef: React.RefObject<HTMLElement | null>) {
  const { pathname } = useLocation()
  const previousPath = useRef(pathname)

  useEffect(() => {
    // Comparing paths (instead of a "first render" flag) stays correct under StrictMode.
    if (previousPath.current === pathname) return
    previousPath.current = pathname
    const heading = mainRef.current?.querySelector<HTMLElement>('[data-page-heading]')
    ;(heading ?? mainRef.current)?.focus()
  }, [pathname, mainRef])
}

export function Layout() {
  const { t, i18n } = useTranslation()
  const auth = useAuth()
  const navigate = useNavigate()
  const mainRef = useRef<HTMLElement>(null)
  useFocusOnRouteChange(mainRef)
  // Spoken guidance for students without a screen reader (page intros, focused controls).
  useSpokenGuide()

  function changeSiteLanguage(next: Language) {
    writeStorage(SITE_LANGUAGE_STORAGE_KEY, next)
    void i18n.changeLanguage(next)
  }

  async function signOut() {
    await auth.signOut()
    announce(t('account.signedOut'))
    void navigate('/')
  }

  // Account links appear once we know whether a student is signed in (no flicker).
  const isHelper = auth.status === 'signedIn' && auth.student?.user.role === 'admin'
  const accountItems = [
    ...(isHelper ? HELPER_ITEMS : []),
    ...(auth.status === 'signedIn' ? SIGNED_IN_ITEMS : auth.status === 'guest' ? GUEST_ITEMS : []),
  ]

  return (
    <div className="flex min-h-screen flex-col">
      <a
        href={`#${MAIN_CONTENT_ID}`}
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-yellow-300 focus:px-4 focus:py-3 focus:text-lg focus:font-bold focus:text-black"
      >
        {t('a11y.skipToContent')}
      </a>

      <header className="border-b-2 border-blue-100 bg-white">
        <div className="mx-auto flex max-w-2xl flex-wrap items-center justify-between gap-2 px-6 py-3">
          <span className="text-2xl font-extrabold tracking-tight text-blue-900">
            {t('app.name')}
          </span>
          <nav aria-label={t('nav.label')}>
            <ul className="flex flex-wrap gap-2">
              {[...NAV_ITEMS, ...accountItems].map(({ to, key }) => (
                <li key={to}>
                  {/* NavLink sets aria-current="page" on the active link automatically. */}
                  <NavLink to={to} end className={navLinkClass}>
                    {t(key)}
                  </NavLink>
                </li>
              ))}
              {auth.status === 'signedIn' && (
                <li>
                  <button type="button" onClick={() => void signOut()} className={navLinkClass}>
                    {t('nav.signOut')}
                  </button>
                </li>
              )}
            </ul>
          </nav>
          <div>
            <label htmlFor="site-language" className="sr-only">
              {t('guide.language')}
            </label>
            <select
              id="site-language"
              value={i18n.language === 'en' ? 'en' : 'my'}
              onChange={(event) => changeSiteLanguage(event.target.value as Language)}
              className="touch-target rounded border-2 border-blue-800 bg-white px-2 py-1 text-base font-bold text-blue-900"
            >
              {SUPPORTED_LANGUAGES.map((lng) => (
                <option key={lng} value={lng}>
                  {t(`settings.languages.${lng}`)}
                </option>
              ))}
            </select>
          </div>
        </div>
      </header>

      <main
        id={MAIN_CONTENT_ID}
        ref={mainRef}
        tabIndex={-1}
        className="mx-auto w-full max-w-2xl flex-1 px-6 py-6"
      >
        <Outlet />
      </main>

      <GuideBar />

      <LiveAnnouncer />
    </div>
  )
}
