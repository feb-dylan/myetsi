import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Outlet, useLocation } from 'react-router'

import { LiveAnnouncer } from '../../accessibility/LiveAnnouncer'

export const MAIN_CONTENT_ID = 'main-content'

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
  const { t } = useTranslation()
  const mainRef = useRef<HTMLElement>(null)
  useFocusOnRouteChange(mainRef)

  return (
    <div className="flex min-h-screen flex-col">
      <a
        href={`#${MAIN_CONTENT_ID}`}
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded focus:bg-yellow-300 focus:px-4 focus:py-3 focus:text-lg focus:font-bold focus:text-black"
      >
        {t('a11y.skipToContent')}
      </a>

      <header className="border-b-2 border-gray-200">
        <div className="mx-auto max-w-2xl px-6 py-3">
          <Link to="/" className="touch-target inline-flex items-center text-xl font-bold">
            {t('app.name')}
          </Link>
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

      <LiveAnnouncer />
    </div>
  )
}
