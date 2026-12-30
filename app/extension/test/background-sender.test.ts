import { afterEach, beforeEach, describe, it } from 'node:test';
import assert from 'node:assert/strict';

import { MESSAGE } from '../src/shared/constants.js';
import { handleBackgroundMessage } from '../src/background/background.js';
import type { ExtensionApi } from '../src/shared/webextension.js';

interface SentMessage {
  tabId: number;
  type: string;
}

let sent: SentMessage[];
let previousChrome: ExtensionApi | undefined;

function installChromeStub(): void {
  sent = [];
  const done = (callback?: (value?: unknown) => void) => callback?.({});
  const api = {
    runtime: {
      sendMessage: async () => undefined,
      getURL: (path: string) => path,
      onMessage: { addListener: () => undefined }
    },
    storage: {
      local: {
        get: (_key: string, callback?: (value: unknown) => void) => done(callback),
        set: (_items: unknown, callback?: () => void) => done(callback),
        remove: (_keys: unknown, callback?: () => void) => done(callback),
        clear: (callback?: () => void) => done(callback)
      }
    },
    tabs: {
      sendMessage: async (tabId: number, message: { type?: string }) => {
        sent.push({ tabId, type: String(message?.type || '') });
        if (message?.type === MESSAGE.PING) return { ok: true, data: { pong: true } };
        return { ok: true, data: { scanned: true } };
      }
    },
    scripting: { executeScript: async () => [] }
  } as unknown as ExtensionApi;
  globalThis.chrome = api;
}

beforeEach(() => {
  previousChrome = globalThis.chrome;
  installChromeStub();
});

afterEach(() => {
  if (previousChrome === undefined) delete globalThis.chrome;
  else globalThis.chrome = previousChrome;
});

describe('Background tab scoping', () => {
  it('scopes content-script scans to the sender tab instead of the claimed tab', async () => {
    await handleBackgroundMessage(
      { type: MESSAGE.SCAN, tabId: 99, url: 'https://example.com/' },
      { id: 'extension', tab: { id: 7, url: 'https://job-boards.greenhouse.io/acme/jobs/123' } }
    );

    assert.deepStrictEqual(sent.map((entry) => entry.tabId), [7, 7]);
    assert.strictEqual(sent.at(-1)?.type, MESSAGE.SCAN);
  });

  it('checks the LinkedIn opt-in gate against the sender tab URL', async () => {
    await assert.rejects(
      () =>
        handleBackgroundMessage(
          { type: MESSAGE.SCAN, tabId: 99, url: 'https://example.com/' },
          { id: 'extension', tab: { id: 7, url: 'https://www.linkedin.com/jobs/view/4300000000/' } }
        ),
      /LinkedIn page detection is disabled/
    );
  });

  it('rejects privileged workflow messages sent by a content script', async () => {
    await assert.rejects(
      () =>
        handleBackgroundMessage(
          { type: MESSAGE.BEGIN_FILL, tabId: 7 },
          { id: 'extension', tab: { id: 7, url: 'https://example.com/' } }
        ),
      /not permitted from content scripts/
    );
  });

  it('rejects non-scan messages from content scripts', async () => {
    await assert.rejects(
      () =>
        handleBackgroundMessage(
          { type: MESSAGE.LOGIN, email: 'a@example.com', password: 'x' },
          { id: 'extension', tab: { id: 7, url: 'https://example.com/' } }
        ),
      /not permitted from content scripts/
    );
  });

  it('keeps popup messages working with an explicit tab id', async () => {
    await handleBackgroundMessage(
      { type: MESSAGE.SCAN, tabId: 42, url: 'https://example.com/' },
      { id: 'extension' }
    );

    assert.deepStrictEqual(sent, [
      { tabId: 42, type: MESSAGE.PING },
      { tabId: 42, type: MESSAGE.SCAN }
    ]);
  });
});
