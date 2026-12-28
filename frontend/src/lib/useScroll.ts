import { useEffect, useRef } from 'react'
import { useLocation, useNavigationType, type Location } from 'react-router'
import { readPlace, writePlace } from './listState'

const GIVE_UP_AFTER = 10_000
const SETTLED_AFTER = 300
const VISITOR_ACTS = ['wheel', 'touchstart', 'pointerdown', 'keydown'] as const

/** One entry of the browser's history. The first page of every visit has the same key. */
export const historyEntry = ({ key, pathname }: Location) => `${key}${pathname}`

/** New pages open at the top; going back or reloading returns to the same place. */
export function useScroll() {
  const location = useLocation()
  const { pathname, hash } = location
  const entry = historyEntry(location)
  const type = useNavigationType()
  const previous = useRef(pathname)

  useEffect(() => {
    history.scrollRestoration = 'manual'
  }, [])

  useEffect(() => {
    const samePage = previous.current === pathname
    previous.current = pathname
    let frame = 0
    let restoring = false
    const target = type === 'POP' ? readPlace(entry)?.scroll : undefined
    if (target !== undefined) {
      // Texts that are still loading change the height, so the place is held
      // until everything marked data-loading is in and the page has settled.
      const started = performance.now()
      let height = 0
      let changed = started
      const restore = () => {
        const now = performance.now()
        const { scrollHeight } = document.documentElement
        if (scrollHeight !== height || document.querySelector('[data-loading]')) {
          height = scrollHeight
          changed = now
        }
        if (Math.abs(window.scrollY - target) > 1) window.scrollTo(0, target)
        restoring = now - changed < SETTLED_AFTER && now - started < GIVE_UP_AFTER
        if (restoring) frame = requestAnimationFrame(restore)
      }
      restore()
    } else if (type === 'POP' || !samePage) {
      const part = hash && document.getElementById(hash.slice(1))
      if (part) part.scrollIntoView()
      else window.scrollTo(0, 0)
    }
    if (type !== 'POP' && !samePage) {
      document.getElementById('main')?.focus({ preventScroll: true })
    }

    const save = () => {
      if (!restoring) writePlace(entry, { scroll: window.scrollY })
    }
    // The visitor moving on by hand ends the restoring.
    const stop = () => {
      restoring = false
      cancelAnimationFrame(frame)
    }
    window.addEventListener('scroll', save, { passive: true })
    for (const event of VISITOR_ACTS) window.addEventListener(event, stop, { passive: true })
    return () => {
      stop()
      window.removeEventListener('scroll', save)
      for (const event of VISITOR_ACTS) window.removeEventListener(event, stop)
    }
  }, [entry, pathname, hash, type])
}
