import { useTranslation } from 'react-i18next'

import { VISIBLE_SUBJECT_IDS, type Grade, type SubjectId } from '../../services/api'

interface Props {
  grade: Grade
  subject: SubjectId
  onSubjectChange: (subject: SubjectId) => void
}

/**
 * Grade and subject for the tutor. A native <select> is used on purpose: every screen reader
 * and mobile browser handles it well, unlike custom dropdowns. Only Grade 12 exists for now,
 * so the grade is plain text rather than a control with a single choice.
 */
export function SubjectPicker({ grade, subject, onSubjectChange }: Props) {
  const { t } = useTranslation()
  return (
    <div className="mt-4 space-y-4">
      <p className="text-lg">
        {t('tutor.gradeLabel')}: <strong>{t('tutor.grade', { grade })}</strong>
      </p>
      <div>
        <label htmlFor="tutor-subject" className="block text-lg font-bold">
          {t('tutor.subjectLabel')}
        </label>
        <select
          id="tutor-subject"
          value={subject}
          onChange={(event) => onSubjectChange(event.target.value as SubjectId)}
          className="touch-target mt-2 w-full rounded-lg border-2 border-gray-700 bg-white px-4 py-3 text-lg"
        >
          {/* DEMO: hidden. Was SUBJECT_IDS (all six subjects). */}
          {VISIBLE_SUBJECT_IDS.map((id) => (
            <option key={id} value={id}>
              {t(`tutor.subjects.${id}`)}
            </option>
          ))}
        </select>
      </div>
    </div>
  )
}
