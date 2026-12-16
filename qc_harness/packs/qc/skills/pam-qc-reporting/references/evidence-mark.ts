/**
 * Annotate a page before taking an evidence screenshot (Playwright, TypeScript).
 *
 *   await focusOn(page, 'Total');                                  // scroll ONCE, before drawing
 *   await mark(page, 'Points used', 'BUG: 36,000 = 45% of 80,000 — cap is 30% = 24,000');
 *   await mark(page, 'Order total', 'OK: 80,000', GREEN);          // control value, green
 *   await page.screenshot({ path: 'KEY_TC-03_points-over-cap.png' });
 *   await clearMarks(page);
 *
 * Red box + yellow label on the wrong value; green box on the value it is checked against.
 * Boxes are position:fixed, so do not scroll between drawing and the screenshot.
 */
import type { Page } from '@playwright/test';

export const RED = '#dc2626';
export const GREEN = '#16a34a';

/** Find the visible leaf whose text starts with `label` (nth from the end), box it and attach a note. */
export async function mark(page: Page, label: string, note: string, color = RED, nth = 0,
                           opts: { climb?: number; side?: 'right' | 'left' } = {}) {
  const climb = opts.climb ?? 2, side = opts.side ?? 'right';
  return page.evaluate(({ label, note, color, nth, climb, side }) => {
    const norm = (s: string) => s.replace(/\s+/g, ' ').trim();
    const leaves = Array.from(document.querySelectorAll('body *')).filter((e) => {
      const el = e as HTMLElement;
      return el.children.length === 0 && !!el.offsetParent && norm(el.textContent || '').startsWith(label);
    }) as HTMLElement[];
    const leaf = leaves[leaves.length - 1 - nth];
    if (!leaf) return false;
    let row: HTMLElement = leaf;                       // climb to the row that holds label + value
    for (let i = 0; i < climb && row.parentElement; i++) row = row.parentElement;
    const r = row.getBoundingClientRect();
    const box = document.createElement('div');
    box.dataset.evidenceMark = '1';
    Object.assign(box.style, { position: 'fixed', left: `${r.left - 4}px`, top: `${r.top - 3}px`,
      width: `${r.width + 8}px`, height: `${r.height + 6}px`, border: `3px solid ${color}`,
      borderRadius: '6px', zIndex: '99998', pointerEvents: 'none', boxSizing: 'border-box' });
    const tag = document.createElement('div');
    tag.dataset.evidenceMark = '1';
    tag.textContent = note;
    Object.assign(tag.style, { position: 'fixed', top: `${r.top - 6}px`,
      ...(side === 'right' ? { left: `${r.right + 14}px` } : { right: `${window.innerWidth - r.left + 14}px` }),
      maxWidth: '520px', background: '#fef08a', color, border: `2px solid ${color}`,
      font: 'bold 15px/1.35 Arial, sans-serif', padding: '6px 10px', borderRadius: '6px',
      zIndex: '99999', pointerEvents: 'none', boxShadow: '0 2px 6px rgba(0,0,0,.25)' });
    document.body.append(box, tag);
    return true;
  }, { label, note, color, nth, climb, side });
}

/** Scroll the block to the middle of the viewport once, before any mark is drawn. */
export async function focusOn(page: Page, label: string) {
  await page.evaluate((label) => {
    const el = Array.from(document.querySelectorAll('body *')).filter((e) =>
      (e as HTMLElement).children.length === 0 && !!(e as HTMLElement).offsetParent &&
      (e.textContent || '').replace(/\s+/g, ' ').trim().startsWith(label)).pop() as HTMLElement | undefined;
    el?.scrollIntoView({ block: 'center' });
  }, label);
  await page.waitForTimeout(500);
}

export async function clearMarks(page: Page) {
  await page.evaluate(() => document.querySelectorAll('[data-evidence-mark]').forEach((e) => e.remove()));
}
