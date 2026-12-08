import { browserLocale, refreshWhenVisible, webConfig } from '@localaze/web';

import de from '../assets/localaze/de.json';
import en from '../assets/localaze/en.json';
import es from '../assets/localaze/es.json';
import { Localaze } from './localaze.g';
import { draw } from './screen';
import './style.css';

const t = Localaze.forLocale(
  browserLocale(Localaze.supportedLocales, Localaze.sourceLocale),
  webConfig(
    {
      apiKey: 'demo-key',
      baseUrl: 'http://127.0.0.1:8794', // the recording's local read API
      applyImmediately: true, // redraw as soon as a release is taken
      onDiagnostic: (message, error) =>
        console.warn(`[localaze] ${message}${error === undefined ? '' : `: ${String(error)}`}`),
    },
    { assets: { de, en, es } },
  ),
);

t.runtime.subscribe(() => draw(t));
await t.runtime.load();
draw(t);

async function check(): Promise<void> {
  const { outcome, version } = await t.runtime.update();
  if (outcome === 'applied') console.info(`[localaze] applied ${version}`);
}

void check();
refreshWhenVisible(check);
setInterval(check, 2000); // a new release shows within seconds, without a reload
