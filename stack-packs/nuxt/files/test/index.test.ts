import { mountSuspended } from '@nuxt/test-utils/runtime'
import { expect, test } from 'vitest'
import IndexPage from '~/pages/index.vue'

test('the home page counts clicks', async () => {
  const page = await mountSuspended(IndexPage)
  expect(page.get('h1').text()).toBe('Get started')
  await page.get('button').trigger('click')
  expect(page.get('button').text()).toBe('Count is 1')
})
