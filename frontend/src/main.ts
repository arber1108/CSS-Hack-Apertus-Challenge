import { provideBrowserGlobalErrorListeners } from '@angular/core';
import { createCustomElement } from '@angular/elements';
import { createApplication } from '@angular/platform-browser';

import { AnswerChatBackend } from './app/answer-backend';
import { CHAT_BACKEND } from './app/chat-backend';
import { registerFont } from './app/font';
import { SttChatBackend } from './app/stt-backend';
import { Voicebot } from './app/voicebot';

/**
 * Registers the Web Component <css-voicebot>. Embed in any page (Angular, Ionic, plain HTML):
 *   <script type="module" src="/widget/main.js"></script>
 *   <css-voicebot lang="de" api-base="https://voicebot.example"></css-voicebot>
 * To switch from speech-to-text replies to Apertus answers, provide another CHAT_BACKEND here.
 * Default (MVP): questions go to POST /api/answer (voice: /api/stt first). Flag `?stt-only` in the
 * host page URL: the bot only shows the transcription (stage 1 test).
 */
registerFont();

const useAnswerApi = !new URLSearchParams(location.search).has('stt-only');

createApplication({
  providers: [
    provideBrowserGlobalErrorListeners(),
    { provide: CHAT_BACKEND, useFactory: () => (useAnswerApi ? new AnswerChatBackend() : new SttChatBackend()) },
  ],
})
  .then((app) => {
    if (!customElements.get('css-voicebot')) {
      customElements.define('css-voicebot', createCustomElement(Voicebot, { injector: app.injector }));
    }
  })
  .catch((err) => console.error(err));
