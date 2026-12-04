import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

const serviceMocks = vi.hoisted(() => ({
  listResumeUploads: vi.fn(),
  deleteResumeUpload: vi.fn(),
  getResumeDownloadUrl: vi.fn((uploadId: string) => `/api/backend/resume-uploads/${uploadId}/download`),
  createResumeUpload: vi.fn(),
  uploadResumeFileToSignedUrl: vi.fn(),
  completeResumeUpload: vi.fn(),
}))

vi.mock('~/features/interviews/services/interview.service', () => ({
  useInterviewService: () => serviceMocks,
}))

vi.mock('vue-i18n', () => ({
  useI18n: () => ({ t: (key: string) => key }),
}))

vi.stubGlobal('definePageMeta', () => {})

import CvsPage from '../pages/cvs.vue'

describe('CV library page', () => {
  beforeEach(() => {
    serviceMocks.listResumeUploads.mockReset()
    serviceMocks.listResumeUploads.mockResolvedValue([])
  })

  it('opens the file picker and loads the saved CV list', async () => {
    const clickSpy = vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(() => {})
    const wrapper = mount(CvsPage, {
      global: {
        mocks: { $t: (key: string) => key },
        stubs: {
          AppButton: { template: '<button type="button"><slot /></button>' },
        },
      },
    })

    await flushPromises()
    expect(serviceMocks.listResumeUploads).toHaveBeenCalledTimes(1)

    await wrapper.get('button').trigger('click')
    expect(clickSpy).toHaveBeenCalledTimes(1)

    clickSpy.mockRestore()
    wrapper.unmount()
  })
})
