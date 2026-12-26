import { useEffect } from 'react'

/** Names the browser tab. Never pass anything about the visitor's views. */
export function useTitle(title?: string) {
  useEffect(() => {
    document.title = title ? `${title} | תור הזהב` : 'תור הזהב: החוקים של הכנסת, מוסברים'
  }, [title])
}
