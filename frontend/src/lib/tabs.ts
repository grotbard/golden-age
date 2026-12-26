/** News between the open tabs of this browser about who is signed in. It never holds views or names. */
type News = 'left' | 'changed'

const me = Math.random()
const channel = () => (typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('golden_session'))

export function tellOtherTabs(news: News) {
  const c = channel()
  c?.postMessage({ from: me, news })
  c?.close()
}

/** Without support, a tab still finds out when it is looked at again. Returns how to stop. */
export function onOtherTab(listen: (news: News) => void): () => void {
  const c = channel()
  if (c) c.onmessage = (e: MessageEvent<{ from: number; news: News }>) => {
    if (e.data.from !== me) listen(e.data.news)
  }
  return () => c?.close()
}
