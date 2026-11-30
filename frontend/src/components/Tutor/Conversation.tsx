import { forwardRef } from 'react'
import { useTranslation } from 'react-i18next'

import type { ConversationMessage } from '../../services/conversationStore'

export const LATEST_ANSWER_ID = 'latest-answer'

interface Props {
  messages: ConversationMessage[]
}

/**
 * The conversation as an ordered list. Not a live region: new answers are announced once by
 * the page, and a live log would make screen readers read the history again.
 *
 * The latest answer gets tabIndex=-1 so Alt+Shift+L can move focus to it for re-reading.
 */
export const Conversation = forwardRef<HTMLDivElement, Props>(function Conversation(
  { messages },
  latestAnswerRef,
) {
  const { t } = useTranslation()

  if (messages.length === 0) {
    return <p className="mt-4 text-lg">{t('tutor.emptyConversation')}</p>
  }

  const latestAnswer = messages.findLast((m) => m.role === 'assistant')

  return (
    <ol className="mt-4 space-y-4" data-testid="conversation">
      {messages.map((message) => {
        const isAnswer = message.role === 'assistant'
        const isLatest = message === latestAnswer
        return (
          <li
            key={message.id}
            className={`rounded-lg border-2 p-4 ${
              isAnswer ? 'border-blue-800 bg-blue-50' : 'border-gray-300 bg-white'
            }`}
          >
            <div
              ref={isLatest ? latestAnswerRef : undefined}
              id={isLatest ? LATEST_ANSWER_ID : undefined}
              tabIndex={isLatest ? -1 : undefined}
              className="focus:outline-4 focus:outline-offset-4 focus:outline-blue-800"
            >
              <p className="text-base font-bold">
                {isAnswer ? t('tutor.tutorLabel') : t('tutor.youLabel')}
              </p>
              {/* lang: the content's own language (not the UI's), so screen readers use a
                  Burmese or English voice for it. */}
              <p lang={message.lang ?? 'my'} className="mt-1 text-xl whitespace-pre-line">
                {message.content}
              </p>
              {isAnswer && message.truncated && (
                <p className="mt-2 text-base">{t('tutor.truncated')}</p>
              )}
              {isAnswer && message.grounded && (
                <p className="mt-2 text-base font-bold">{t('tutor.fromTextbook')}</p>
              )}
              {isAnswer && !message.grounded && message.mode === 'free' && (
                <p className="mt-2 text-base italic">{t('tutor.freeAnswer')}</p>
              )}
              {isAnswer && !message.grounded && message.mode !== 'free' && (
                <p className="mt-2 text-base italic">{t('tutor.notVerified')}</p>
              )}
            </div>
          </li>
        )
      })}
    </ol>
  )
})
