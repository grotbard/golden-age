import { type ReactNode, useEffect, useId, useRef } from 'react'
import { NotReviewed } from './Notes'

export const REASONS_FAILED = 'לא הצלחנו לטעון את ההסבר והציטוט. הם נמצאים גם בדף החוק.'
export const REASONS_LOADING = 'טוען את ההסבר'

/** What a direction of a law means and why it has it. The browser's own dialog: it holds the
 * keyboard inside, closes with Esc and gives the focus back to the button that opened it. */
export function Window({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    box.current?.showModal()
    // Read from its name on, and not from the first link.
    box.current?.querySelector('h2')?.focus()
  }, [])
  return (
    <dialog ref={box} aria-labelledby={id} onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && box.current?.close()}
      className="w-[min(36rem,calc(100vw-2rem))] rounded bg-white p-0 text-start text-ink backdrop:bg-ink/50">
      <div className="p-5 sm:p-6">
        <h2 id={id} tabIndex={-1} className="text-heading outline-none">{title}</h2>
        {children}
        <div className="mt-2"><NotReviewed /></div>
        <button type="button" className="btn-primary mt-5" onClick={() => box.current?.close()}>סגירה</button>
      </div>
    </dialog>
  )
}
