import { useTranslation } from 'react-i18next'

import { usePageTitle } from '../../accessibility/usePageTitle'
import { PageHeading } from '../../components/PageHeading/PageHeading'
import { ShortcutHelp } from '../../components/VoiceControls/ShortcutHelp'
import { VoiceControls } from '../../components/VoiceControls/VoiceControls'

/** Voice session screen. */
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
        <VoiceControls />
      </section>

      <ShortcutHelp />
    </>
  )
}
