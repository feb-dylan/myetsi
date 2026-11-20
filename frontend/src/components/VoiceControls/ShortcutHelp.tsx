import { useTranslation } from 'react-i18next'

import { SHORTCUTS } from '../../accessibility/keyboard'

const ITEMS = [
  ['record', SHORTCUTS.record],
  ['play', SHORTCUTS.play],
  ['replay', SHORTCUTS.replay],
  ['latestAnswer', SHORTCUTS.latestAnswer],
  ['stop', SHORTCUTS.stop],
] as const

/** Lists the page shortcuts. Keys are spaced ("Alt + Shift + R") so screen readers say each one. */
export function ShortcutHelp() {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="shortcuts-title" className="mt-10">
      <h2 id="shortcuts-title" className="text-2xl font-bold">
        {t('shortcuts.title')}
      </h2>
      <p className="mt-2 text-lg">{t('shortcuts.intro')}</p>
      <dl className="mt-3 space-y-2 text-lg">
        {ITEMS.map(([key, combo]) => (
          <div key={key} className="flex flex-wrap gap-x-4">
            <dt>
              <kbd className="rounded border border-gray-400 bg-gray-100 px-2 font-mono">
                {combo.split('+').join(' + ')}
              </kbd>
            </dt>
            <dd>{t(`shortcuts.${key}`)}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
