import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { linkClass } from '../Form/styles'

/** Shown on account pages to guests. */
export function SignInRequired() {
  const { t } = useTranslation()
  return (
    <div className="mt-4 space-y-3">
      <p className="text-lg">{t('account.signInRequired')}</p>
      <ul className="space-y-2">
        <li>
          <Link to="/login" className={linkClass}>
            {t('nav.signIn')}
          </Link>
        </li>
        <li>
          <Link to="/register" className={linkClass}>
            {t('nav.register')}
          </Link>
        </li>
      </ul>
    </div>
  )
}

/** While the first "who is signed in?" check runs. */
export function AccountLoading() {
  const { t } = useTranslation()
  return (
    <p className="mt-4 text-lg" aria-busy="true">
      {t('history.loading')}
    </p>
  )
}
