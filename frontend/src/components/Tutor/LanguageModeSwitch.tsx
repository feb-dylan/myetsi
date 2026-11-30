import { useTranslation } from 'react-i18next'

import {
  ANSWER_LANGUAGES,
  STUDY_MODES,
  type AnswerLanguage,
  type StudyMode,
  type SubjectId,
} from '../../services/api'

interface Props {
  /** The chosen subject: book mode answers from its textbook. */
  subject: SubjectId
  language: AnswerLanguage
  mode: StudyMode
  onLanguageChange: (language: AnswerLanguage) => void
  onModeChange: (mode: StudyMode) => void
}

const groupClass = 'mt-4 rounded-lg border-2 border-gray-700 p-4'
const optionClass = 'touch-target flex items-center gap-3 text-lg'
const radioClass = 'h-6 w-6 shrink-0'

/**
 * Two switches the student can change at any time: the language of questions and answers
 * (Burmese / English) and where answers come from (the textbook / general knowledge).
 * Native radio groups: every screen reader announces them as "English, radio button, 2 of 2,
 * checked", and arrow keys move between the options.
 */
export function LanguageModeSwitch({
  subject,
  language,
  mode,
  onLanguageChange,
  onModeChange,
}: Props) {
  const { t } = useTranslation()
  const subjectName = t(`tutor.subjects.${subject}`)
  return (
    <div>
      <fieldset className={groupClass}>
        <legend className="px-1 text-lg font-bold">{t('tutor.languageLabel')}</legend>
        <p id="answer-language-hint" className="text-base">
          {t('tutor.languageHint')}
        </p>
        <div className="mt-2 flex flex-wrap gap-x-8">
          {ANSWER_LANGUAGES.map((code) => (
            <label key={code} className={optionClass}>
              <input
                type="radio"
                name="answer-language"
                value={code}
                checked={language === code}
                onChange={() => onLanguageChange(code)}
                aria-describedby="answer-language-hint"
                className={radioClass}
              />
              {/* Each option in its own language, so screen readers pronounce it right. */}
              <span lang={code}>{t(`tutor.languages.${code}`)}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className={groupClass}>
        <legend className="px-1 text-lg font-bold">{t('tutor.modeLabel')}</legend>
        <div className="mt-2 space-y-2">
          {STUDY_MODES.map((id) => (
            <div key={id} className="flex items-start gap-3">
              <input
                id={`study-mode-${id}`}
                type="radio"
                name="study-mode"
                value={id}
                checked={mode === id}
                onChange={() => onModeChange(id)}
                aria-describedby={`study-mode-${id}-hint`}
                className={`${radioClass} mt-3`}
              />
              <div>
                <label htmlFor={`study-mode-${id}`} className={`${optionClass} font-bold`}>
                  {t(`tutor.modes.${id}.label`, { subject: subjectName })}
                </label>
                <p id={`study-mode-${id}-hint`} className="text-base">
                  {t(`tutor.modes.${id}.hint`, { subject: subjectName })}
                </p>
              </div>
            </div>
          ))}
        </div>
      </fieldset>
    </div>
  )
}
