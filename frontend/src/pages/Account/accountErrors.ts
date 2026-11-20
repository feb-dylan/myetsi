import type { TFunction } from 'i18next'

import { ApiError } from '../../services/api'

export type AccountField = 'username' | 'password' | 'displayName' | 'currentPassword' | 'form'

/** Error codes with their own message under account.errors. */
const KNOWN = new Set([
  'invalid_username',
  'username_taken',
  'password_too_short',
  'password_too_long',
  'password_too_common',
  'password_same_as_username',
  'invalid_display_name',
  'invalid_credentials',
  'wrong_password',
  'rate_limited',
  'accounts_unavailable',
  'network',
  'not_authenticated',
  'conversation_not_found',
])

const FIELDS: Record<string, AccountField> = {
  invalid_username: 'username',
  username_taken: 'username',
  password_too_short: 'password',
  password_too_long: 'password',
  password_too_common: 'password',
  password_same_as_username: 'password',
  invalid_display_name: 'displayName',
  wrong_password: 'currentPassword',
}

export function errorCode(error: unknown): string {
  return error instanceof ApiError ? error.code : 'server'
}

/** A Burmese (or English) message for an account/history error, and the field it is about. */
export function describeError(
  t: TFunction,
  error: unknown,
): { message: string; field: AccountField } {
  const code = errorCode(error)
  const field = FIELDS[code] ?? 'form'
  if (code === 'rate_limited' && error instanceof ApiError && error.retryAfterSeconds) {
    return {
      message: t('account.errors.rate_limited_wait', { seconds: error.retryAfterSeconds }),
      field,
    }
  }
  if (code === 'timeout') return { message: t('account.errors.network'), field }
  return { message: t(`account.errors.${KNOWN.has(code) ? code : 'server'}`), field }
}
