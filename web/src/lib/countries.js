/** MusicBrainz release countries: ISO codes, plus its own for "everywhere", Europe and countries that are gone. */
import { t } from './i18n.js';

const OWN = () => ({
  XW: t('Worldwide'), XE: t('Europe'), XU: t('Unknown country'), XG: t('East Germany'), XC: t('Czechoslovakia'),
  SU: t('Soviet Union'), YU: t('Yugoslavia'),
});

export function countryName(code, lang) {
  const own = OWN()[code];
  if (own) return own;
  try {
    return new Intl.DisplayNames([lang], { type: 'region' }).of(code) || code;
  } catch {
    return code; // not a region code
  }
}
