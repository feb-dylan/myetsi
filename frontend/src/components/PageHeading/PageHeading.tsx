import type { ReactNode } from 'react'

/**
 * The single <h1> of a page. tabIndex={-1} lets the layout move focus here after
 * navigation (so screen readers announce the new page) without adding it to the Tab order.
 */
export function PageHeading({ children }: { children: ReactNode }) {
  return (
    <h1 tabIndex={-1} data-page-heading className="text-3xl font-bold">
      {children}
    </h1>
  )
}
