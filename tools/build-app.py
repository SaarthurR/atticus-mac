#!/usr/bin/env python3
"""Copy the Mac app's own overlay pages into app/, so the previews on this site are the real interface.

Usage: tools/build-app.py [path to the atticus repo]   (default ~/Projects/atticus; it is only read)
The app fills the same two markers in Atticus.swift's loadPage. The shim stands in for the native side.
"""
import sys
from pathlib import Path

ui = Path(sys.argv[1] if len(sys.argv) > 1 else '~/Projects/atticus').expanduser() / 'ui'
out = Path(__file__).resolve().parent.parent / 'app'

SHIM = '''<script>
// This site's stand-in for the Mac app: messages go to the page that holds this frame.
const up = n => ({ postMessage: m => frameElement?.on?.(n, m) });
window.webkit = { messageHandlers: { c: up('c'), h: up('h'), agents: up('agents') } };
Object.defineProperty(navigator, 'language', { value: 'en-US' }); Object.defineProperty(navigator, 'languages', { value: ['en-US'] });
{ const f = HTMLElement.prototype.focus; HTMLElement.prototype.focus = function () { f.call(this, { preventScroll: true }); };   // never scroll the page around it
  const t = window.setTimeout; window.setTimeout = (fn, ms, ...a) => ms === 60000 ? 0 : t(fn, ms, ...a); }   // questions do not expire while someone reads
addEventListener('click', e => {
  if (e.target.closest?.('#x, #fold')) { e.stopPropagation(); up('c').postMessage({ close: true }); }
  else if (!e.target.closest?.('button')) { e.stopPropagation(); up('c').postMessage({ tap: true }); }
}, true);
</script>
'''
BOX = '''<style>
  html { -webkit-text-size-adjust: 100%; cursor: pointer; } body { pointer-events: none; }
  :is(.rewrite, .picks, .ok, .rewrite-note) button, #x, #fold { pointer-events: auto; }
  #comp, .elapsed, .picks button:nth-child(6) { display: none !important; }   /* typing needs the real app, and a demo has no honest timer */
</style>
'''
AGENTS = '''<style>
  html { -webkit-text-size-adjust: 100%; } body { pointer-events: none; overflow: hidden; } .chip .head, .pill { pointer-events: auto; }
  .ctl, .clear, .hide-all, .inside .actions button { display: none !important; }   /* they open the app's own windows */
</style>
'''

def build(name, to, style):
    html = (ui / name).read_text()
    assert html.count('/*TOKENS*/') == 1 and html.count('/*ORBS*/') == 1, f'{name}: markers moved, see loadPage in Atticus.swift'
    html = html.replace('/*TOKENS*/', (ui / 'tokens.css').read_text()).replace('/*ORBS*/', (ui / 'orbs.js').read_text())
    at = html.index('</style>') + len('</style>')
    (out / to).write_text(html[:at] + '\n' + style + SHIM + html[at:])

out.mkdir(exist_ok=True)
build('ui.html', 'box.html', BOX)
build('agents.html', 'agents.html', AGENTS)
