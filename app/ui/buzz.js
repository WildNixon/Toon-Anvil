/**
 * The phone buzzes: something waits for this player. Every buzz goes through here.
 *
 * Some phones cannot (an iPhone gives a page no way to), and a browser may say
 * no. There the edge of the screen lights up, once or twice, and is gone.
 * Whoever asked their device for less motion gets no light: what the buzz is
 * for always stands on the screen in words as well.
 */

/** `ms` as navigator.vibrate takes it. `quiet`: only a tap answered, so no light in its place. */
export function buzz(ms, { quiet = false } = {}) {
  try { if (navigator.vibrate?.(ms)) return; } catch { /* not on this device */ }
  if (quiet || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  document.querySelector('.buzz-flash')?.remove();
  const light = document.createElement('div');
  light.className = `buzz-flash${Array.isArray(ms) ? ' is-twice' : ''}`;
  light.setAttribute('aria-hidden', 'true');
  light.addEventListener('animationend', () => light.remove());
  document.body.append(light);
}
