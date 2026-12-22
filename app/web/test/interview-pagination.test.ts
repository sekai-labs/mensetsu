import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ request: vi.fn() }))

vi.mock('~/services/api.client', () => ({
  useApiClient: () => ({ request: mocks.request }),
}))

import { useInterviewService } from '../features/interviews/services/interview.service'

describe('interview collection pagination', () => {
  beforeEach(() => mocks.request.mockReset())

  it('collects all resume-upload pages using the opaque cursor', async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const cursor = new URL(url, 'http://localhost').searchParams.get('cursor')
      return cursor
        ? { items: [{ upload_id: 'upload-2' }], next_cursor: null }
        : { items: [{ upload_id: 'upload-1' }], next_cursor: 'signed-next-page' }
    })

    const uploads = await useInterviewService().listResumeUploads()

    expect(uploads.map(({ upload_id }) => upload_id)).toEqual(['upload-1', 'upload-2'])
    expect(mocks.request).toHaveBeenNthCalledWith(
      1,
      '/api/v1/resume-uploads?limit=100'
    )
    expect(mocks.request).toHaveBeenNthCalledWith(
      2,
      '/api/v1/resume-uploads?limit=100&cursor=signed-next-page'
    )
  })

  it('collects all application pages without reusing an expired cursor', async () => {
    mocks.request.mockImplementation(async (url: string) => {
      const cursor = new URL(url, 'http://localhost').searchParams.get('cursor')
      return cursor
        ? { items: [{ id: 'application-2' }], next_cursor: null }
        : { items: [{ id: 'application-1' }], next_cursor: 'signed-app-page' }
    })

    const applications = await useInterviewService().listApplications()

    expect(applications.map(({ id }) => id)).toEqual(['application-1', 'application-2'])
    expect(mocks.request).toHaveBeenNthCalledWith(
      2,
      '/api/v1/applications?limit=100&cursor=signed-app-page'
    )
  })
})
