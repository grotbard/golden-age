import { useEffect, useRef } from 'react'
import { useLocation, useNavigationType } from 'react-router-dom'
import { readPlace, writePlace } from './listState'

const GIVE_UP_AFTER = 3000

/** New pages open at the top; going back returns to the same place. */
export function useScroll() {
  const { key, pathname } = useLocation()
  const type = useNavigationType()
  const previous = useRef(pathname)

  useEffect(() => {
    history.scrollRestoration = 'manual'
  }, [])

  useEffect(() => {
    const samePage = previous.current === pathname
    previous.current = pathname
    let frame = 0
    if (type === 'POP') {
      // The page may still be loading, so wait until it is tall enough.
      const target = readPlace(key)?.scroll ?? 0
      const started = performance.now()
      const restore = () => {
        window.scrollTo(0, target)
        if (Math.abs(window.scrollY - target) > 2 && performance.now() - started < GIVE_UP_AFTER) {
          frame = requestAnimationFrame(restore)
        }
      }
      restore()
    } else if (!samePage) {
      window.scrollTo(0, 0)
      document.getElementById('main')?.focus({ preventScroll: true })
    }

    const save = () => writePlace(key, { scroll: window.scrollY })
    // The visitor scrolling by hand ends the restoring.
    const stop = () => cancelAnimationFrame(frame)
    window.addEventListener('scroll', save, { passive: true })
    window.addEventListener('wheel', stop, { passive: true })
    window.addEventListener('touchstart', stop, { passive: true })
    return () => {
      stop()
      window.removeEventListener('scroll', save)
      window.removeEventListener('wheel', stop)
      window.removeEventListener('touchstart', stop)
    }
  }, [key, pathname, type])
}
