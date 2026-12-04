import { provideBrowserGlobalErrorListeners } from '@angular/core';
import { createCustomElement } from '@angular/elements';
import { createApplication } from '@angular/platform-browser';

import { AnswerChatBackend } from './app/answer-backend';
import { CHAT_BACKEND } from './app/chat-backend';
import { SttChatBackend } from './app/stt-backend';
import { Voicebot } from './app/voicebot';

/**
 * Registers the Web Component <css-voicebot>. Embed in any page (Angular, Ionic, plain HTML):
 *   <script type="module" src="/widget/main.js"></script>
 *   <css-voicebot lang="de" api-base="https://voicebot.example"></css-voicebot>
 * To switch from speech-to-text replies to Apertus answers, provide another CHAT_BACKEND here.
 * Flag `?answer-api` in the host page URL: text questions go to POST /api/answer (CSS-37 manual test,
 * until Stage 2 has its endpoint).
 */
const useAnswerApi = new URLSearchParams(location.search).has('answer-api');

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
