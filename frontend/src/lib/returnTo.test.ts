import { expect, it } from 'vitest'
import { safePath } from './returnTo'

it('returns to a page of the site', () => {
  expect(safePath('/laws?term=25')).toBe('/laws?term=25')
})

it('ignores an address outside it, and the sign-in page', () => {
  for (const path of [null, '', 'https://evil.example', '//evil.example', '/\\evil.example', '/\t/evil.example', '/x/..//evil.example', 'javascript:alert(1)', 'laws', '/login', '/login?login=failed']) {
    expect(safePath(path)).toBe('/')
  }
})
