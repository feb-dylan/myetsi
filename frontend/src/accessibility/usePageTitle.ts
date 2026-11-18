import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'

/** Sets document.title to "<page> | MyETSI" — the first thing a screen reader reads on a tab. */
export function usePageTitle(pageTitle: string): void {
  const { t } = useTranslation()
  useEffect(() => {
    document.title = `${pageTitle} | ${t('app.name')}`
  }, [pageTitle, t])
}
